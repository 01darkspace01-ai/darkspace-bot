import os
import sys
import tempfile
import time
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="darkspace-test-")
os.environ.update({
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", f"sqlite+aiosqlite:///{_tmp}/test.db"),
    "UPLOAD_DIR": f"{_tmp}/uploads",
    "BOT_TOKEN": "",
    "ADMIN_IDS": "1000",
    "ADMIN_LOGIN": "adminofdarkspace",
    "ADMIN_PASSWORD": "darkadminspace",
    "PUBLIC_URL": "https://example.test",
    "DEV_AUTH": "false",
})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402

from app.catalog import seed_products, seed_services  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.domain import ensure_main_admin  # noqa: E402
from app.main import app  # noqa: E402
from app.security import sign_init_data  # noqa: E402

ADMIN = 1000
CLIENT = 2000
STRANGER = 3000

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
PDF = b"%PDF-1.4 test"


def auth(telegram_id: int, lang: str = "ru") -> dict:
    init = sign_init_data({"auth_date": int(time.time()), "query_id": "q",
                           "user": {"id": telegram_id, "first_name": "T", "language_code": lang}}, "")
    return {"X-Telegram-Init-Data": init}


@pytest_asyncio.fixture
async def client():
    from app import notify

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        await seed_services(s)
        await seed_products(s)
        await ensure_main_admin(s)
    notify.sent.clear()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c


@pytest.fixture
def sent():
    from app import notify

    return notify.sent
