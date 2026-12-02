from fastapi import Depends, Header, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import get_session
from ..domain import Actor, Upload, ensure_profile, resolve_actor
from ..i18n import guess_lang
from ..security import InitDataError, validate_init_data


async def current_actor(
    session: AsyncSession = Depends(get_session),
    x_telegram_init_data: str | None = Header(default=None),
    x_dev_user: str | None = Header(default=None),
) -> Actor:
    """Every Mini App request carries Telegram initData; its signature is checked here."""
    settings = get_settings()
    tg_user: dict | None = None
    if x_telegram_init_data:
        try:
            data = validate_init_data(x_telegram_init_data, settings.bot_token, settings.init_data_max_age)
        except InitDataError:
            raise HTTPException(401, "error.forbidden")
        tg_user = data.get("user")
    elif settings.dev_auth and x_dev_user:
        tg_user = {"id": int(x_dev_user), "first_name": "Dev", "language_code": "ru"}
    if not tg_user or "id" not in tg_user:
        raise HTTPException(401, "error.forbidden")

    telegram_id = int(tg_user["id"])
    profile = await ensure_profile(session, telegram_id, tg_user.get("first_name"), tg_user.get("username"))
    if not profile.language:
        profile.language = guess_lang(tg_user.get("language_code"))
    await session.commit()
    return await resolve_actor(session, telegram_id)


async def read_uploads(files: list[UploadFile] | None) -> list[Upload]:
    out = []
    for f in (files or [])[:10]:
        data = await f.read()
        if data:
            out.append(Upload(data=data, filename=f.filename or "file", mime=f.content_type))
    return out
