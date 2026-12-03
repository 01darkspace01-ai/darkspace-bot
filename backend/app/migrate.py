"""Tiny forward-only migrations for PostgreSQL.

`create_all` creates new tables but never changes existing ones, so columns added after the
first deploy are added here. Every statement is idempotent (IF NOT EXISTS)."""

import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

log = logging.getLogger("darkspace.migrate")

STATEMENTS = [
    # v2: price negotiation + shop orders
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS kind VARCHAR(16) NOT NULL DEFAULT 'service'",
    "ALTER TABLE orders ALTER COLUMN service_id DROP NOT NULL",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS client_offer BIGINT",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS agreed_by VARCHAR(16)",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS cancelled_by VARCHAR(16)",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS cancel_reason TEXT",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS stock_taken BOOLEAN NOT NULL DEFAULT false",
]


async def migrate(engine: AsyncEngine) -> None:
    if engine.dialect.name != "postgresql":
        return  # SQLite is only used for tests and is always created from scratch
    async with engine.begin() as conn:
        for stmt in STATEMENTS:
            await conn.execute(text(stmt))
    log.info("migrations applied")
