# Krikbuzz Live — Real-Time Cricket Match Centre with AI

A production-grade, mobile-first live cricket match centre built with **Python (FastAPI)**, **PostgreSQL**, **Redis Pub/Sub**, **WebSockets**, **Gemini AI**, and **React + Tailwind CSS (PWA)**.

---

## Architecture Overview

- **`backend/`**: FastAPI + Uvicorn + `asyncpg` + `redis.asyncio` + native WebSockets.
  - **Hot Path**: Ball delivery (`Simulator` or `Admin`) → PostgreSQL `INSERT` with monotonic `seq` → Redis Pub/Sub → WebSocket fan-out in **< 50ms**.
  - **Cold Path**: Async Gemini AI ball commentary (`asyncio.create_task`) and innings summaries never block the live feed.
- **`frontend/`**: React 19 + Vite + Tailwind CSS + `vite-plugin-pwa` (offline scorecard cache, wicket browser notifications, Web Speech API voice Q&A).
- **`docker-compose.yml`**: PostgreSQL 16, Redis 7, plus a `--profile scale` mode running **2 FastAPI instances behind Nginx** to demonstrate horizontal WebSocket scaling (G1).

---

## Quick Start

### 1. Configure Environment
```bash
cp .env.example .env
# Add your GEMINI_API_KEY in .env (optional: deterministic fallbacks work even without a key)
```

### 2. Start PostgreSQL & Redis
```bash
docker compose up -d postgres redis
```

### 3. Run Backend (`backend/`)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 4. Run Frontend (`frontend/`)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### Horizontal Scaling Demo (G1: 2 FastAPI Instances + Redis Pub/Sub)
```bash
docker compose --profile scale up --build
```
Nginx load-balances HTTP and WebSocket traffic across `backend-1` and `backend-2` on `http://localhost:8080`, synchronized via Redis Pub/Sub.

---

## API & WebSocket Contract

| Endpoint | Description |
|---|---|
| `GET /api/health` | Returns `{"status": "ok"}` |
| `POST /api/auth/signup` | `{email, password, name}` → `{"token", "user"}` (role: `fan`) |
| `POST /api/auth/login` | `{email, password}` → `{"token", "user"}` |
| `GET /api/matches` | List matches + live scorecards |
| `GET /api/matches/:id/balls?since=<seq>` | Returns `{"balls": [...]}` for all deliveries with `seq > since` |
| `WS /ws?matchId=<id>&since=<seq>` | Replays missed balls in order, then streams live `"type": "ball"` frames |
| `POST /api/matches/:id/predictions` | `{innings, over, bucket}` (`0-5`, `6-10`, `11+`). Locked once over starts; 1 per fan/over |
| `GET /api/matches/:id/leaderboard` | Live prediction leaderboard (`10` exact, `3` adjacent) |
| `POST /api/matches/:id/chat` | `{text}` — rate-limited (5 msgs / 10s → `429`), AI moderated (`422` on abuse) |
| `POST /api/matches/:id/ask` | `{question}` → `{"answer": "..."}` grounded strictly in DB stats |
| `POST /api/matches/:id/simulate` | Admin-only (`403` for fans) |

Seeded demo accounts:
- **Fan**: `fan@krikbuzz.live` / `fan123`
- **Admin**: `admin@krikbuzz.live` / `admin123`

---

## Walkthrough Deep-Dive

1. **How does a reconnecting fan get missed balls without duplicates or gaps?**
   - Every ball is persisted with a strictly increasing integer `seq` (`UNIQUE(match_id, seq)`).
   - On `/ws?matchId=<id>&since=<seq>`, `WebSocketHub.connect_and_replay` marks the socket as `replaying=True`, queries `balls WHERE seq > since ORDER BY seq ASC`, streams them, then flushes any live balls buffered during the DB query (deduplicating by `seq`), before switching to live streaming.

2. **How do we stop the AI from inventing stats?**
   - `scorecard.py` deterministically aggregates every batter's runs/balls/4s/6s/SR, bowler's overs/runs/wickets/economy, extras, and fall of wickets directly from PostgreSQL.
   - `ask_match_ai` passes only that structured JSON snapshot with `temperature=0.0` and explicit instructions to refuse any question not answerable from the JSON.

3. **What breaks first at 100,000 concurrent fans?**
   - **Single-node WebSocket memory/FD limits & fan-out CPU**, followed by **DB connection pool saturation** during mass reconnect replay storms.
   - **Mitigations**: Horizontal WS nodes behind L4/L7 LB using Redis Pub/Sub (already implemented for G1), caching recent `balls` in a Redis Stream/Sorted Set so reconnect replays don't hit PostgreSQL, and jittered client reconnect backoff.

---

## Running Tests

```bash
# Unit tests (no DB required)
cd backend
pytest tests/test_unit.py -v

# Full Contract + 50-Client WS Load Test (with backend running on :8000)
pytest tests/test_contract_and_load.py -v
```
