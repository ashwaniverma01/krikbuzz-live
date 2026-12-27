from __future__ import annotations

import logging
from typing import Optional
import asyncpg
import bcrypt

from app.config import get_settings

logger = logging.getLogger("krikbuzz.db")

_pool: Optional[asyncpg.Pool] = None

SCHEMA_SQL = """
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'fan' CHECK (role IN ('fan', 'admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS matches (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    team_a TEXT NOT NULL,
    team_b TEXT NOT NULL,
    overs_limit INT NOT NULL DEFAULT 5,
    status TEXT NOT NULL DEFAULT 'live' CHECK (status IN ('live', 'innings_break', 'completed')),
    current_innings INT NOT NULL DEFAULT 1,
    innings_summary_json JSONB DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS balls (
    id BIGSERIAL PRIMARY KEY,
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    seq INT NOT NULL,
    innings INT NOT NULL DEFAULT 1,
    over_num INT NOT NULL,
    ball_in_over INT NOT NULL,
    legal_ball_num INT NOT NULL,
    batsman TEXT NOT NULL,
    non_striker TEXT NOT NULL,
    bowler TEXT NOT NULL,
    runs_batter INT NOT NULL DEFAULT 0,
    runs_extras INT NOT NULL DEFAULT 0,
    extra_type TEXT CHECK (extra_type IN ('wide', 'noball', 'bye', 'legbye') OR extra_type IS NULL),
    is_wicket BOOLEAN NOT NULL DEFAULT FALSE,
    wicket_type TEXT,
    commentary TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (match_id, seq)
);

CREATE INDEX IF NOT EXISTS idx_balls_match_seq ON balls (match_id, seq ASC);
CREATE INDEX IF NOT EXISTS idx_balls_match_innings_over ON balls (match_id, innings, over_num);

CREATE TABLE IF NOT EXISTS predictions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    innings INT NOT NULL,
    over_num INT NOT NULL,
    bucket TEXT NOT NULL CHECK (bucket IN ('0-5', '6-10', '11+')),
    points_awarded INT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (match_id, user_id, innings, over_num)
);

CREATE INDEX IF NOT EXISTS idx_predictions_match_user ON predictions (match_id, user_id);

CREATE TABLE IF NOT EXISTS chat_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    user_name TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_match_created ON chat_messages (match_id, created_at DESC);
"""


async def init_db() -> asyncpg.Pool:
    global _pool
    settings = get_settings()
    _pool = await asyncpg.create_pool(
        dsn=settings.database_url,
        min_size=2,
        max_size=20,
    )
    async with _pool.acquire() as conn:
        await conn.execute(SCHEMA_SQL)
        await _seed_initial_data(conn)
    logger.info("PostgreSQL pool initialized and schema ensured.")
    return _pool


async def close_db() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("Database pool is not initialized")
    return _pool


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


async def _seed_initial_data(conn: asyncpg.Connection) -> None:
    # Seed default admin and demo fan accounts
    admin_hash = _hash_password("admin123")
    fan_hash = _hash_password("fan123")

    await conn.execute(
        """
        INSERT INTO users (email, password_hash, name, role)
        VALUES ($1, $2, $3, 'admin')
        ON CONFLICT (email) DO NOTHING
        """,
        "admin@krikbuzz.live",
        admin_hash,
        "Krikbuzz Admin",
    )
    await conn.execute(
        """
        INSERT INTO users (email, password_hash, name, role)
        VALUES ($1, $2, $3, 'fan')
        ON CONFLICT (email) DO NOTHING
        """,
        "fan@krikbuzz.live",
        fan_hash,
        "Demo Fan",
    )

    # Seed always-live 'demo' match
    await conn.execute(
        """
        INSERT INTO matches (id, title, team_a, team_b, overs_limit, status, current_innings)
        VALUES ('demo', 'India vs Australia — Live T5 Clash', 'IND', 'AUS', 5, 'live', 1)
        ON CONFLICT (id) DO NOTHING
        """
    )
