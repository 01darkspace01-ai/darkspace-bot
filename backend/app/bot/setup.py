"""Bot profile: name, description ("what can this bot do"), commands, menu button, webhook."""

import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeDefault, MenuButtonWebApp, WebAppInfo

from ..config import get_settings
from ..i18n import LANGS, t
from .handlers import router

log = logging.getLogger("darkspace.bot")


def create_bot() -> Bot | None:
    settings = get_settings()
    if not settings.bot_token:
        log.warning("BOT_TOKEN is not set: the bot is disabled")
        return None
    return Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    return dp


async def _safe(coro, what: str) -> None:
    try:
        await coro
    except Exception as e:  # noqa: BLE001
        log.warning("bot setup %s failed: %s", what, e)


async def configure_profile(bot: Bot) -> None:
    """Make the bot look finished: localized name, descriptions, commands and the menu button."""
    settings = get_settings()
    for lang in (None, *LANGS):  # None = default for every other language (Russian texts)
        code = lang or "ru"
        await _safe(bot.set_my_name(t(code, "bot.name"), language_code=lang), "name")
        await _safe(bot.set_my_description(t(code, "bot.description"), language_code=lang), "description")
        await _safe(bot.set_my_short_description(t(code, "bot.short_description"), language_code=lang), "short")
        await _safe(bot.set_my_commands(
            [BotCommand(command="start", description=t(code, "cmd.start")),
             BotCommand(command="app", description=t(code, "cmd.app")),
             BotCommand(command="lang", description=t(code, "cmd.lang"))],
            scope=BotCommandScopeDefault(), language_code=lang), "commands")
    if settings.public_url.startswith("https://"):
        await _safe(bot.set_chat_menu_button(menu_button=MenuButtonWebApp(
            text="DarkSpace", web_app=WebAppInfo(url=settings.webapp_url))), "menu button")


async def set_webhook(bot: Bot) -> None:
    settings = get_settings()
    url = settings.public_url.rstrip("/") + "/tg/webhook"
    await bot.set_webhook(url, secret_token=settings.webhook_secret, drop_pending_updates=False,
                          allowed_updates=["message", "callback_query"])
    log.info("webhook set to %s", url)
