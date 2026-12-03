"""Push notifications through the bot. Each recipient gets the text in their own language.

Never raises: a failed Telegram send must not break the business action.
"""

import html
import logging
from collections.abc import Callable
from urllib.parse import quote

from aiogram import Bot
from aiogram.types import BufferedInputFile, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .db import SessionLocal
from .i18n import money, t
from .models import AccessRequest, Company, NotificationLog, Order, Payment, StoredFile, TgProfile, User
from .storage import read_bytes

log = logging.getLogger("darkspace.notify")

_bot: Bot | None = None

# Captured messages (used by tests and when no bot is configured)
sent: list[dict] = []


def set_bot(bot: Bot | None) -> None:
    global _bot
    _bot = bot


def esc(value) -> str:
    return html.escape(str(value or "—"))


def fmt_dt(dt) -> str:
    from datetime import timezone

    if dt is None:
        return "—"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(get_settings().tz).strftime("%d.%m.%Y %H:%M")


# --- keyboards ------------------------------------------------------------------

def app_button(lang: str, path: str = "/", key: str = "btn.open_app") -> InlineKeyboardButton | None:
    settings = get_settings()
    if not settings.public_url.startswith("https://"):
        return None
    url = settings.webapp_url + ("?p=" + quote(path, safe="/") if path and path != "/" else "")
    return InlineKeyboardButton(text=t(lang, key), web_app=WebAppInfo(url=url))


def kb(*rows: list[InlineKeyboardButton | None]) -> InlineKeyboardMarkup | None:
    clean = [[b for b in row if b is not None] for row in rows]
    clean = [row for row in clean if row]
    return InlineKeyboardMarkup(inline_keyboard=clean) if clean else None


def cb(lang: str, key: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=t(lang, key), callback_data=data)


# --- delivery -------------------------------------------------------------------

Render = Callable[[str], tuple[str, InlineKeyboardMarkup | None]]


async def _lang_of(session: AsyncSession, telegram_id: int) -> str:
    profile = await session.get(TgProfile, telegram_id)
    return profile.language if profile and profile.language else "ru"


async def _send(telegram_id: int, event: str, text: str, markup=None, file: StoredFile | None = None) -> None:
    sent.append({"to": telegram_id, "event": event, "text": text})
    ok, error = True, None
    if _bot is not None:
        try:
            if file is not None:
                async with SessionLocal() as s:
                    path = BufferedInputFile(await read_bytes(s, file), filename=file.original_name)
                if file.mime in ("image/jpeg", "image/png", "image/webp"):
                    await _bot.send_photo(telegram_id, path, caption=text, reply_markup=markup)
                else:
                    await _bot.send_document(telegram_id, path, caption=text, reply_markup=markup)
            else:
                await _bot.send_message(telegram_id, text, reply_markup=markup)
        except Exception as e:  # noqa: BLE001
            ok, error = False, str(e)[:1000]
            log.warning("notify %s to %s failed: %s", event, telegram_id, e)
            if file is not None:  # fall back to plain text if the file could not be sent
                try:
                    await _bot.send_message(telegram_id, text, reply_markup=markup)
                    ok = True
                except Exception:  # noqa: BLE001
                    pass
    try:
        async with SessionLocal() as s:
            s.add(NotificationLog(telegram_id=telegram_id, event=event, ok=ok, error=error))
            await s.commit()
    except Exception as e:  # noqa: BLE001
        log.warning("notification log failed: %s", e)


async def _send_extra_files(telegram_id: int, files: list[StoredFile]) -> None:
    if _bot is None:
        return
    for f in files[:5]:
        try:
            async with SessionLocal() as s:
                data = await read_bytes(s, f)
            await _bot.send_document(telegram_id, BufferedInputFile(data, filename=f.original_name))
        except Exception as e:  # noqa: BLE001
            log.warning("file send failed: %s", e)


async def admin_telegram_ids(session: AsyncSession) -> list[int]:
    """Main admins: ADMIN_IDS plus every Telegram account signed in with the main admin login."""
    from .models import AdminSession, Role

    signed_in = (await session.scalars(
        select(AdminSession.telegram_id).join(User, User.id == AdminSession.user_id)
        .where(User.is_active.is_(True), User.role == Role.MAIN_ADMIN))).all()
    return sorted(get_settings().admin_id_set | set(signed_in))


async def to_admins(session: AsyncSession, event: str, render: Render, file: StoredFile | None = None,
                    extra_files: list[StoredFile] | None = None) -> None:
    for admin_id in await admin_telegram_ids(session):
        lang = await _lang_of(session, admin_id)
        text, markup = render(lang)
        await _send(admin_id, event, text, markup, file)
        if extra_files:
            await _send_extra_files(admin_id, extra_files)


async def to_telegram(session: AsyncSession, telegram_id: int | None, event: str, render: Render) -> None:
    if not telegram_id:
        return
    lang = await _lang_of(session, telegram_id)
    text, markup = render(lang)
    await _send(telegram_id, event, text, markup)


async def to_company(session: AsyncSession, company_id: int, event: str, render: Render,
                     include_inactive: bool = False) -> None:
    q = select(User).where(User.company_id == company_id, User.telegram_id.is_not(None))
    if not include_inactive:
        q = q.where(User.is_active.is_(True))
    for user in (await session.scalars(q)).all():
        await to_telegram(session, user.telegram_id, event, render)


def title(order: Order, lang: str) -> str:
    """What the order is about: the service name, or the shop items."""
    if order.service is not None:
        return order.service.name(lang)
    items = list(order.items)
    text = ", ".join(f"{i.name(lang)} ×{i.qty}" for i in items[:3])
    return text + (" …" if len(items) > 3 else "")


def items_list(order: Order, lang: str) -> str:
    return "\n".join(f"• {esc(i.name(lang))} × {i.qty} = {money(i.price * i.qty, lang)}" for i in order.items)


def open_order(lang: str, order_id: int):
    return app_button(lang, f"/orders/{order_id}", "btn.open_order")


# --- events: to main admins -----------------------------------------------------------

async def access_request_created(session: AsyncSession, req: AccessRequest, files_count: int) -> None:
    files = (await session.scalars(select(StoredFile).where(StoredFile.access_request_id == req.id))).all()

    def render(lang):
        text = t(lang, "n.access_request", company=esc(req.company_name), inn=esc(req.inn), sphere=esc(req.sphere),
                 address=esc(req.address), contact=esc(req.contact_name), position=esc(req.contact_position),
                 phone=esc(req.phone), files=files_count)
        # approving needs a login and password made up by the admin, so it happens in the app
        return text, kb([app_button(lang, "/requests", "btn.approve"), cb(lang, "btn.reject", f"acc_no:{req.id}")])

    await to_admins(session, "access_request", render, extra_files=list(files))


async def order_created(session: AsyncSession, order: Order) -> None:
    def render(lang):
        text = t(lang, "n.new_order", order=order.id, company=esc(order.company.name),
                 service=esc(title(order, lang)), urgency=t(lang, f"urgency.{order.urgency}"),
                 description=esc(order.description[:1500]))
        return text, kb([app_button(lang, f"/orders/{order.id}", "btn.set_price")])

    await to_admins(session, "new_order", render, extra_files=list(order.files))


async def counter_offered(session: AsyncSession, order: Order, comment: str | None) -> None:
    def render(lang):
        c = t(lang, "n.comment", comment=esc(comment)) if comment else ""
        text = t(lang, "n.counter_offer", company=esc(order.company.name), service=esc(title(order, lang)),
                 order=order.id, offer=money(order.client_offer, lang), price=money(order.price, lang), comment=c)
        return text, kb([cb(lang, "btn.accept_amount", f"cnt_ok:{order.id}")],
                        [cb(lang, "btn.counter_price", f"cnt_price:{order.id}"),
                         cb(lang, "btn.cancel_order", f"cnt_no:{order.id}")],
                        [open_order(lang, order.id)])

    await to_admins(session, "counter_offer", render)


async def shop_order_created(session: AsyncSession, order: Order) -> None:
    def render(lang):
        c = t(lang, "n.comment", comment=esc(order.description)) if order.description else ""
        text = t(lang, "n.shop_order", order=order.id, company=esc(order.company.name),
                 items=items_list(order, lang), price=money(order.price, lang), comment=c)
        return text, kb([cb(lang, "btn.confirm", f"shop_ok:{order.id}"), cb(lang, "btn.cancel_order", f"shop_no:{order.id}")],
                        [open_order(lang, order.id)])

    await to_admins(session, "shop_order", render)


async def price_accepted(session: AsyncSession, order: Order) -> None:
    def render(lang):
        return (t(lang, "n.price_accepted", company=esc(order.company.name), price=money(order.price, lang),
                  service=esc(title(order, lang)), order=order.id),
                kb([app_button(lang, f"/orders/{order.id}", "btn.open_order")]))

    await to_admins(session, "price_accepted", render)


async def price_declined(session: AsyncSession, order: Order) -> None:
    def render(lang):
        return (t(lang, "n.price_declined", company=esc(order.company.name), price=money(order.price, lang),
                  service=esc(title(order, lang)), order=order.id),
                kb([app_button(lang, f"/orders/{order.id}", "btn.open_order")]))

    await to_admins(session, "price_declined", render)


async def receipt_uploaded(session: AsyncSession, payment: Payment) -> None:
    order = payment.order
    file = payment.files[0] if payment.files else None

    def render(lang):
        text = t(lang, "n.receipt", company=esc(order.company.name), order=order.id,
                 service=esc(title(order, lang)), amount=money(payment.amount, lang),
                 date=fmt_dt(payment.uploaded_at))
        return text, kb([cb(lang, "btn.confirm", f"pay_ok:{payment.id}"), cb(lang, "btn.reject", f"pay_no:{payment.id}")],
                        [app_button(lang, f"/orders/{order.id}", "btn.open_order")])

    await to_admins(session, "receipt", render, file=file)


async def not_done(session: AsyncSession, order: Order) -> None:
    def render(lang):
        return (t(lang, "n.not_done", company=esc(order.company.name), order=order.id,
                  service=esc(title(order, lang)), comment=esc(order.decline_comment)),
                kb([app_button(lang, f"/orders/{order.id}", "btn.open_order")]))

    await to_admins(session, "not_done", render)


async def confirmed_done(session: AsyncSession, order: Order) -> None:
    def render(lang):
        return (t(lang, "n.confirmed_done", company=esc(order.company.name), order=order.id,
                  service=esc(title(order, lang))), None)

    await to_admins(session, "confirmed_done", render)


# --- events: to company admins -----------------------------------------------------------

async def access_approved(session: AsyncSession, telegram_id: int, company: Company, login: str, password: str) -> None:
    def render(lang):
        return (t(lang, "n.access_approved", company=esc(company.name), login=esc(login), password=esc(password)),
                kb([app_button(lang, "/login", "btn.login")]))

    await to_telegram(session, telegram_id, "access_approved", render)


async def access_rejected(session: AsyncSession, req: AccessRequest) -> None:
    def render(lang):
        return t(lang, "n.access_rejected", company=esc(req.company_name), reason=esc(req.reject_reason)), None

    await to_telegram(session, req.telegram_id, "access_rejected", render)


async def price_set(session: AsyncSession, order: Order, counter: bool = False) -> None:
    def render(lang):
        comment = t(lang, "n.comment", comment=esc(order.admin_comment)) if order.admin_comment else ""
        key = "n.price_countered" if counter else "n.price_set"
        text = t(lang, key, service=esc(title(order, lang)), order=order.id,
                 price=money(order.price, lang), comment=comment)
        return text, kb([cb(lang, "btn.accept_price", f"price_ok:{order.id}")],
                        [cb(lang, "btn.counter_price", f"price_cnt:{order.id}"),
                         cb(lang, "btn.decline_price", f"price_no:{order.id}")],
                        [open_order(lang, order.id)])

    await to_company(session, order.company_id, "price_set", render)


async def counter_accepted(session: AsyncSession, order: Order) -> None:
    def render(lang):
        return (t(lang, "n.counter_accepted", service=esc(title(order, lang)), order=order.id,
                  price=money(order.price, lang)), kb([open_order(lang, order.id)]))

    await to_company(session, order.company_id, "counter_accepted", render)


async def shop_order_confirmed(session: AsyncSession, order: Order) -> None:
    def render(lang):
        return (t(lang, "n.shop_confirmed", order=order.id, price=money(order.price, lang), items=items_list(order, lang)),
                kb([open_order(lang, order.id)]))

    await to_company(session, order.company_id, "shop_confirmed", render)


async def order_cancelled(session: AsyncSession, order: Order) -> None:
    def render(lang):
        r = t(lang, "n.reason", reason=esc(order.cancel_reason)) if order.cancel_reason else ""
        if order.cancelled_by == "admin":
            text = t(lang, "n.cancelled_by_admin", service=esc(title(order, lang)), order=order.id, reason=r)
            return text, kb([open_order(lang, order.id)])
        return t(lang, "n.cancelled_by_client", company=esc(order.company.name), service=esc(title(order, lang)),
                 order=order.id), kb([open_order(lang, order.id)])

    if order.cancelled_by == "admin":
        await to_company(session, order.company_id, "order_cancelled", render)
    else:
        await to_admins(session, "order_cancelled", render)


async def ask_done(session: AsyncSession, order: Order) -> None:
    def render(lang):
        key = "n.ask_received" if order.kind == "product" else "n.ask_done"
        return (t(lang, key, service=esc(title(order, lang)), order=order.id),
                kb([cb(lang, "btn.yes", f"done_yes:{order.id}"), cb(lang, "btn.no", f"done_no:{order.id}")]))

    await to_company(session, order.company_id, "ask_done", render)


async def payment_approved(session: AsyncSession, payment: Payment) -> None:
    from .queries import company_balance

    balance = await company_balance(session, payment.company_id)

    def render(lang):
        return (t(lang, "n.payment_approved", amount=money(payment.amount, lang), order=payment.order_id,
                  debt=money(balance.debt, lang)),
                kb([app_button(lang, f"/orders/{payment.order_id}", "btn.open_order")]))

    await to_company(session, payment.company_id, "payment_approved", render)


async def payment_rejected(session: AsyncSession, payment: Payment) -> None:
    def render(lang):
        return (t(lang, "n.payment_rejected", amount=money(payment.amount, lang), order=payment.order_id,
                  reason=esc(payment.reject_reason)),
                kb([app_button(lang, f"/orders/{payment.order_id}", "btn.open_order")]))

    await to_company(session, payment.company_id, "payment_rejected", render)


async def terminated(session: AsyncSession, company: Company) -> None:
    await to_company(session, company.id, "terminated", lambda lang: (t(lang, "n.terminated"), None),
                     include_inactive=True)


async def restored(session: AsyncSession, company: Company, user: User, login: str | None, password: str | None) -> None:
    def render(lang):
        if login:
            return (t(lang, "n.restored_new", company=esc(company.name), login=esc(login), password=esc(password)),
                    kb([app_button(lang)]))
        return t(lang, "n.restored", company=esc(company.name)), kb([app_button(lang)])

    await to_telegram(session, user.telegram_id, "restored", render)
