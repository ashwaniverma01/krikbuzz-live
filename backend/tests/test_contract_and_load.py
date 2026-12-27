"""
End-to-end Contract & 50-Client WebSocket Load Test.
Run against a live server (default http://localhost:8000):
    pytest tests/test_contract_and_load.py -v
"""
import asyncio
import json
import os
import time
import uuid

import httpx
import pytest
import websockets

BASE_URL = os.getenv("KRIKBUZZ_TEST_URL", "http://localhost:8000")
WS_BASE = BASE_URL.replace("http://", "ws://").replace("https://", "wss://")


@pytest.mark.asyncio
async def test_full_contract_and_50_ws_clients():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=15.0) as client:
        # 1. Health
        r = await client.get("/api/health")
        assert r.status_code == 200
        assert r.json() == {"status": "ok"}

        # 2. Signup fan & login admin
        fan_email = f"fan_{uuid.uuid4().hex[:8]}@test.local"
        r = await client.post("/api/auth/signup", json={"email": fan_email, "password": "pass123", "name": "Test Fan"})
        assert r.status_code == 201
        fan_token = r.json()["token"]
        assert r.json()["user"]["role"] == "fan"

        r = await client.post("/api/auth/login", json={"email": "admin@krikbuzz.live", "password": "admin123"})
        assert r.status_code == 200
        admin_token = r.json()["token"]
        assert r.json()["user"]["role"] == "admin"

        # 3. Role enforcement on /simulate
        r = await client.post("/api/matches/demo/simulate", json={"count": 1}, headers={"Authorization": f"Bearer {fan_token}"})
        assert r.status_code == 403

        # 4. Matches & balls?since=0
        r = await client.get("/api/matches")
        assert r.status_code == 200
        assert any(m["id"] == "demo" for m in r.json()["matches"])

        r = await client.get("/api/matches/demo/balls?since=0")
        assert r.status_code == 200
        initial_balls = r.json()["balls"]
        last_seq = initial_balls[-1]["seq"] if initial_balls else 0

        # 5. 50 concurrent WebSocket clients receiving a simulated ball within 1s
        async def ws_wait_for_ball(target_seq: int) -> float:
            uri = f"{WS_BASE}/ws?matchId=demo&since={last_seq}"
            async with websockets.connect(uri) as ws:
                while True:
                    raw = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    msg = json.loads(raw)
                    if msg.get("type") == "ball" and msg.get("seq", 0) >= target_seq:
                        return time.perf_counter()

        # Connect 50 clients first, then trigger 1 admin ball
        clients_ready = []
        sockets = []
        for _ in range(50):
            ws = await websockets.connect(f"{WS_BASE}/ws?matchId=demo&since={last_seq}")
            sockets.append(ws)

        t_send = time.perf_counter()
        sim_res = await client.post(
            "/api/matches/demo/simulate",
            json={"count": 1},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert sim_res.status_code == 200
        new_seq = sim_res.json()["delivered"][0]["seq"]

        async def recv_until_seq(ws):
            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout=3.0)
                msg = json.loads(raw)
                if msg.get("type") == "ball" and msg.get("seq") == new_seq:
                    return time.perf_counter() - t_send

        latencies = await asyncio.gather(*(recv_until_seq(ws) for ws in sockets))
        for ws in sockets:
            await ws.close()

        max_latency = max(latencies)
        assert max_latency < 1.0, f"Max WS fanout latency {max_latency:.3f}s exceeded 1.0s"

        # 6. Reconnect replay check (since = last_seq should replay new_seq)
        async with websockets.connect(f"{WS_BASE}/ws?matchId=demo&since={last_seq}") as ws:
            replayed_seqs = []
            for _ in range(5):
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    msg = json.loads(raw)
                    if msg.get("type") == "ball":
                        replayed_seqs.append(msg["seq"])
                        if new_seq in replayed_seqs:
                            break
                except asyncio.TimeoutError:
                    break
            assert new_seq in replayed_seqs
            assert replayed_seqs == sorted(replayed_seqs)

        # 7. Chat moderation (422) & rate limit (429)
        r = await client.post(
            "/api/matches/demo/chat",
            json={"text": "You are an idiot"},
            headers={"Authorization": f"Bearer {fan_token}"},
        )
        assert r.status_code == 422

        statuses = []
        for i in range(6):
            r = await client.post(
                "/api/matches/demo/chat",
                json={"text": f"Go India! #{i}"},
                headers={"Authorization": f"Bearer {fan_token}"},
            )
            statuses.append(r.status_code)
        assert 429 in statuses

        # 8. Ask the match
        r = await client.post("/api/matches/demo/ask", json={"question": "Who is the top scorer?"})
        assert r.status_code == 200
        assert isinstance(r.json()["answer"], str) and len(r.json()["answer"]) > 5

        # 9. Predictions: valid, duplicate 409, leaderboard
        sc = (await client.get("/api/matches/demo/scorecard")).json()
        target_over = sc["oversLimit"]
        if sc["currentOver"] < target_over:
            r = await client.post(
                "/api/matches/demo/predictions",
                json={"innings": sc["currentInnings"], "over": target_over, "bucket": "6-10"},
                headers={"Authorization": f"Bearer {fan_token}"},
            )
            assert r.status_code == 201
            # Duplicate -> 409
            r2 = await client.post(
                "/api/matches/demo/predictions",
                json={"innings": sc["currentInnings"], "over": target_over, "bucket": "11+"},
                headers={"Authorization": f"Bearer {fan_token}"},
            )
            assert r2.status_code == 409

        r = await client.get("/api/matches/demo/leaderboard")
        assert r.status_code == 200
        assert "leaderboard" in r.json()
