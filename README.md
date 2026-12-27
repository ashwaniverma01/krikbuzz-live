<div align="center">

# 🏏 Krikbuzz Live
### Real-Time Cricket Match Centre with Grounded AI

![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS-v4-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791?style=for-the-badge&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-7_Pub%2FSub-DC382D?style=for-the-badge&logo=redis&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini_AI-3.5_Flash_Lite-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)

**Sub-second WebSocket fan-out · Lossless `seq`-based reconnect replay · Over predictions & live leaderboard · AI-moderated fan chat · Zero-hallucination "Ask the Match" · PWA + Voice Q&A**

</div>

---

## ⚡ Architecture (Hot Path vs. Cold Path)

```mermaid
flowchart LR
    Sim["Ball Simulator / Admin"] -->|1. Insert monotonic seq| PG[(PostgreSQL)]
    Sim -->|2. Publish < 50ms| Redis[(Redis Pub/Sub)]
    Redis --> WS1["FastAPI Hub #1"]
    Redis --> WS2["FastAPI Hub #2"]
    WS1 --> Fans["Connected Fans (WS)"]
    WS2 --> Fans
    Sim -.->|3. Async Cold Path| AI["Gemini AI Commentary & Summary"]
    AI -.->|4. Push commentary| Redis
```

- **Hot Path (`< 50ms`)**: Ball deliveries never wait for LLM calls. Every delivery is persisted with a strictly increasing `seq` and fanned out immediately over WebSockets.
- **Cold Path (Async)**: Ball-by-ball commentary and innings highlights run via `asyncio.create_task` and push updates seamlessly once ready.

---

## 🚀 Quick Start

<details open>
<summary><b>1. Configure Environment (<code>.env.example</code>)</b></summary>

```powershell
cp .env.example .env
# Add your GEMINI_API_KEY in .env
```

```env
# Server
APP_ENV=development
PORT=8000
INSTANCE_ID=api-1

# Database & Redis (Docker Postgres mapped to 5433)
DATABASE_URL=postgresql://krikbuzz:krikbuzz@127.0.0.1:5433/krikbuzz
REDIS_URL=redis://localhost:6379/0

# Auth
JWT_SECRET=change-me-in-production-super-secret-key
JWT_EXPIRES_HOURS=24

# Gemini AI (https://aistudio.google.com/apikey)
GEMINI_API_KEY=your-gemini-api-key-here
GEMINI_MODEL=gemini-3.5-flash-lite

# Simulator
SIMULATOR_ENABLED=true
SIMULATOR_INTERVAL_SEC=2.5

# CORS
CORS_ORIGINS=http://localhost:5173,http://localhost:3000,http://localhost:8080
```

</details>

<details open>
<summary><b>2. Start PostgreSQL & Redis (Docker)</b></summary>

```powershell
docker compose up -d postgres redis
```

> **Multi-Instance Scaling Demo (G1 — 2 FastAPI instances + Nginx + Redis Pub/Sub):**
> ```powershell
> docker compose --profile scale up --build
> ```
> Exposes load-balanced HTTP & WebSocket traffic on `http://localhost:8080`.

</details>

<details open>
<summary><b>3. Run Backend & Frontend</b></summary>

**Terminal 1 — FastAPI Backend:**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --reload-dir app --port 8000
```

**Terminal 2 — React + Tailwind Frontend:**
```powershell
cd frontend
npm install
npm run dev
```

Open **`http://localhost:5173`** in your browser.

</details>

---

## 📋 Feature Status

| Requirement | Status | Implementation |
|---|---|---|
| **M1** Auth & Roles (`fan`, `admin`) | ✅ Complete | JWT + bcrypt, server-side RBAC (`403` on `/simulate` for fans) |
| **M2** Live Feed & Scorecard | ✅ Complete | Monotonic `seq`, legal-ball overs, wides/no-balls, CRR, `demo` simulator (`2.5s`) |
| **M3** Realtime & Reconnect Replay | ✅ Complete | `/ws?matchId=&since=`, DB replay + live buffer deduplication |
| **M4** Predictions & Leaderboard | ✅ Complete | Over locking, 1 per fan/over (`409`), `10`/`3`/`0` scoring, live leaderboard |
| **M5** Fan Chat & Moderation | ✅ Complete | Rate limit (`5/10s` → `429`), AI + regex moderation (`422`) |
| **M6** Grounded AI Commentary & Ask | ✅ Complete | Async non-blocking commentary, deterministic DB JSON Q&A |
| **M7** Mobile-First UI & A11y | ✅ Complete | Responsive React + Tailwind, ARIA live regions, loading/empty/error states |
| **G1** 2-Instance Redis Pub/Sub | ✅ Complete | `docker-compose.yml --profile scale` (2× FastAPI + Nginx + Redis) |
| **G2** AI Innings Summary | ✅ Complete | 3-highlight summary generated & broadcast when an innings ends |
| **Bonus** PWA, Wicket Alerts, Voice Ask | ✅ Complete | Offline scorecard PWA, Browser Notifications on wickets, Web Speech API |

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full system diagram, data model, and trade-offs.

---

## 🤖 AI Usage Log

- **Runtime AI Provider**: Google **Gemini (`gemini-3.5-flash-lite`)** via `backend/app/ai_service.py`:
  1. **Ball Commentary**: Generates 1-sentence TV-style commentary asynchronously from ball JSON only (`asyncio.create_task`, never blocking the WS hot path).
  2. **Chat Moderation**: Fast regex pre-filter + Gemini toxicity classifier returning HTTP `422` on abuse.
  3. **Ask the Match**: Receives only deterministic PostgreSQL scorecard JSON (`compute_scorecard`) at `temperature=0.0` with strict refusal instructions for unanswerable questions.
  4. **Innings Summary (G2)**: Generates 3 bullet highlights from completed innings stats.
- **Development Assistance**: Built with AI coding assistance (Antigravity) for scaffolding, FastAPI/React implementation, tests, and deployment configuration.

---

## 🔑 Seeded Demo Accounts

| Role | Email | Password | Capabilities |
|---|---|---|---|
| **Fan** | `fan@krikbuzz.live` | `fan123` | Predictions, Fan Chat, Ask AI, Live Feed |
| **Admin** | `admin@krikbuzz.live` | `admin123` | All Fan features + `POST /api/matches/:id/simulate` |

---

## 📡 API & WebSocket Contract

<details>
<summary><b>Click to expand all endpoints & WebSocket frame formats</b></summary>

| Method & Path | Auth | Description |
|---|---|---|
| `GET /api/health` | Public | Returns `{"status": "ok"}` |
| `POST /api/auth/signup` | Public | `{email, password, name}` → `{"token", "user"}` (role: `fan`) |
| `POST /api/auth/login` | Public | `{email, password}` → `{"token", "user"}` |
| `GET /api/matches` | Public | List matches with live scorecards |
| `GET /api/matches/:id/balls?since=<seq>` | Public | Returns `{"balls": [...]}` for all deliveries with `seq > since` |
| `WS /ws?matchId=<id>&since=<seq>` | Public | Replays missed balls in order, then streams `"type": "ball"` frames |
| `POST /api/matches/:id/predictions` | Bearer | `{innings, over, bucket}` (`0-5`, `6-10`, `11+`). Locked once over starts; 1 per fan/over |
| `GET /api/matches/:id/leaderboard` | Public | Live prediction leaderboard (`10` exact, `3` adjacent bucket) |
| `POST /api/matches/:id/chat` | Bearer | `{text}` — rate-limited (5 msgs / 10s → `429`), AI moderated (`422` on abuse) |
| `POST /api/matches/:id/ask` | Public | `{question}` → `{"answer": "..."}` grounded strictly in DB stats |
| `POST /api/matches/:id/simulate` | Admin | Deliver simulated ball(s) (`403` for fans) |

</details>

---

## 🧪 Running Tests

```powershell
# Unit tests (scorecard math, prediction scoring, moderation filter)
cd backend
.\.venv\Scripts\pytest.exe tests/test_unit.py -v

# Full Contract + 50-Client WebSocket Load Test (with backend running on :8000)
.\.venv\Scripts\pytest.exe tests/test_contract_and_load.py -v
```

---

## ☁️ Free Cloud Deployment (Render + Vercel)

<details>
<summary><b>Click for 1-click Render Blueprint + Vercel setup</b></summary>

1. **Backend + PostgreSQL on Render**: Connect this repo as a **Blueprint** using [`render.yaml`](render.yaml) and paste your `GEMINI_API_KEY`.
2. **Frontend on Vercel**: Import this repo with **Root Directory** = `frontend` and set environment variable `VITE_API_URL` = your Render backend URL.

</details>

---

## 🧠 Walkthrough Architecture Notes

<details>
<summary><b>1. How does a reconnecting fan get missed balls without duplicates or gaps?</b></summary>

Every delivery is persisted with a strictly increasing integer `seq` (`UNIQUE(match_id, seq)`). When a client reconnects to `/ws?matchId=<id>&since=<seq>`, `WebSocketHub.connect_and_replay` marks the socket `replaying=True`, queries `balls WHERE seq > since ORDER BY seq ASC`, streams missed balls, and flushes any live balls buffered during the query (deduplicating by `seq`) before switching to live streaming.

</details>

<details>
<summary><b>2. How do we stop the AI from inventing stats?</b></summary>

`scorecard.py` deterministically computes all batting, bowling, extras, overs, and fall-of-wickets stats directly from PostgreSQL. `ask_match_ai` passes only this structured JSON snapshot to Gemini (`temperature=0.0`) with strict instructions to cite only provided figures and refuse anything outside the dataset.

</details>

<details>
<summary><b>3. What breaks first at 100,000 concurrent fans?</b></summary>

Single-node WebSocket file descriptors/memory and fan-out CPU, followed by PostgreSQL connection pool saturation during mass reconnect replay storms. Mitigations: horizontal WS nodes behind L4/L7 LB via Redis Pub/Sub (`docker-compose.yml --profile scale`), caching recent balls in a Redis Sorted Set/Stream for replays, and jittered client reconnect backoff.

</details>
