# Krikbuzz Live — Architecture

## 1. System Diagram

```mermaid
flowchart TB
    Client["Mobile / Desktop React PWA"]
    LB["Nginx / Cloud Edge (HTTPS + WSS)"]
    API1["FastAPI Instance 1 (Simulator + Hub)"]
    API2["FastAPI Instance 2 (Hub)"]
    Redis["Redis 7 (Pub/Sub + Rate Limiter)"]
    PG[("PostgreSQL 16 (Persistent Store)")]
    Gemini["Gemini AI (3.5-flash-lite)"]

    Client <-->|REST + WS /ws?matchId=&since=| LB
    LB <--> API1
    LB <--> API2
    API1 <-->|Pub/Sub krikbuzz:match:*| Redis
    API2 <-->|Pub/Sub krikbuzz:match:*| Redis
    API1 <--> PG
    API2 <--> PG
    API1 -.->|Async Commentary / Moderation / Ask AI| Gemini
```

---

## 2. Data Model (PostgreSQL)

- **`users`**: `id (UUID PK)`, `email (UNIQUE)`, `password_hash (bcrypt)`, `name`, `role ('fan' | 'admin')`, `created_at`
- **`matches`**: `id (TEXT PK, e.g. 'demo')`, `title`, `team_a`, `team_b`, `overs_limit`, `status ('live' | 'innings_break' | 'completed')`, `current_innings`, `innings_summary_json (JSONB)`, `created_at`
- **`balls`**: `id (BIGSERIAL PK)`, `match_id (FK)`, `seq (INT)`, `innings`, `over_num`, `ball_in_over`, `legal_ball_num`, `batsman`, `non_striker`, `bowler`, `runs_batter`, `runs_extras`, `extra_type`, `is_wicket`, `wicket_type`, `commentary`, `created_at` — **`UNIQUE (match_id, seq)`**
- **`predictions`**: `id (UUID PK)`, `match_id (FK)`, `user_id (FK)`, `innings`, `over_num`, `bucket ('0-5' | '6-10' | '11+')`, `points_awarded (INT NULL)`, `created_at` — **`UNIQUE (match_id, user_id, innings, over_num)`**
- **`chat_messages`**: `id (UUID PK)`, `match_id (FK)`, `user_id (FK)`, `user_name`, `text`, `created_at`

---

## 3. Key Architectural Trade-Offs

### A. Hot-Path vs. Cold-Path Separation
- **Decision**: Persist ball (`seq`) → publish to Redis/WebSocket immediately (`< 50ms`), and run Gemini commentary + innings summaries asynchronously via `asyncio.create_task`.
- **Trade-off**: Commentary arrives ~300–800ms after the ball chip appears, in exchange for **zero LLM latency on the live score feed**.

### B. Lossless Reconnect Replay (`since=<seq>`)
- **Decision**: On `/ws?matchId=<id>&since=<seq>`, the server marks the socket `replaying=True`, queries `balls WHERE seq > since ORDER BY seq ASC`, streams missed balls, and flushes any live balls buffered during the DB query (deduplicated by `seq`) before switching to live streaming.
- **Trade-off**: Slightly more per-connection state during the brief replay window, guaranteeing **zero missed or duplicate deliveries** on flaky mobile networks.

### C. Zero-Hallucination "Ask the Match"
- **Decision**: `scorecard.py` deterministically aggregates batting, bowling, extras, overs, and fall of wickets from PostgreSQL into a compact JSON snapshot. Gemini (`temperature=0.0`) receives only that JSON and is instructed to refuse anything outside it.
- **Trade-off**: Cannot answer open-ended trivia not in the match dataset, in exchange for **100% factual accuracy** on match numbers.

### D. Native WebSockets (`ws`) + Redis Pub/Sub vs. Single-Node In-Memory
- **Decision**: FastAPI native WebSockets paired with `redis.asyncio` Pub/Sub (`krikbuzz:match:*`), with automatic in-memory fallback when Redis is absent (e.g., free-tier single-instance hosting).
- **Trade-off**: Simple deployment on free-tier PaaS while remaining horizontally scalable (`docker-compose.yml --profile scale`).

### E. What Breaks First at 100,000 Fans?
- **Bottlenecks**: Single-node WebSocket file descriptors/memory and fan-out CPU, followed by PostgreSQL read saturation during mass reconnect replay storms.
- **Mitigations**: Multiple WS hubs behind L4/L7 load balancing via Redis Pub/Sub, caching recent deliveries in a Redis Sorted Set/Stream for replays, and jittered client reconnect backoff.
