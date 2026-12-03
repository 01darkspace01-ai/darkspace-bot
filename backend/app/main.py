import asyncio
import logging
from contextlib import asynccontextmanager

from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import notify
from .api.routes import public_router
from .api.routes import router as api_router
from .bot.setup import configure_profile, create_bot, create_dispatcher, set_webhook
from .catalog import seed_products, seed_services
from .config import get_settings
from .db import SessionLocal, init_db
from .domain import DomainError, ensure_main_admin
from .storage import FileRejected

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("darkspace")

settings = get_settings()
bot = create_bot()
dp = create_dispatcher()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    await init_db()
    async with SessionLocal() as session:
        await seed_services(session)
        await seed_products(session)
        await ensure_main_admin(session)
    notify.set_bot(bot)

    polling_task = None
    if bot is not None:
        await configure_profile(bot)
        if settings.public_url.startswith("https://"):
            await set_webhook(bot)
        else:
            await bot.delete_webhook(drop_pending_updates=False)
            polling_task = asyncio.create_task(dp.start_polling(bot, handle_signals=False))
            log.info("bot started in polling mode")
    yield
    if polling_task:
        await dp.stop_polling()
        polling_task.cancel()
    if bot is not None:
        await bot.session.close()


app = FastAPI(title="DarkSpace Service", lifespan=lifespan, docs_url=None, redoc_url=None)
app.include_router(api_router)
app.include_router(public_router)


@app.exception_handler(DomainError)
async def domain_error(_: Request, exc: DomainError):
    return JSONResponse({"error": exc.code}, status_code=exc.status)


@app.exception_handler(FileRejected)
async def file_rejected(_: Request, exc: FileRejected):
    return JSONResponse({"error": exc.code}, status_code=400)


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code)


@app.get("/health")
async def health():
    return {"ok": True}


@app.post("/tg/webhook")
async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str | None = Header(default=None)):
    if bot is None or x_telegram_bot_api_secret_token != settings.webhook_secret:
        raise HTTPException(403, "forbidden")
    update = Update.model_validate(await request.json(), context={"bot": bot})
    await dp.feed_update(bot, update)
    return {"ok": True}


# --- Mini App (built React app) ---------------------------------------------------------
if (settings.static_dir / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=settings.static_dir / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        candidate = (settings.static_dir / path).resolve()
        if path and candidate.is_file() and settings.static_dir.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(settings.static_dir / "index.html", headers={"Cache-Control": "no-cache"})
