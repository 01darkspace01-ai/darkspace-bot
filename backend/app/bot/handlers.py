"""Bot chat: /start with language choice, role-based welcome, quick-action buttons."""

import logging
import re

from aiogram import F, Router
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message

from .. import domain
from ..db import SessionLocal
from ..domain import DomainError, ensure_profile, resolve_actor
from ..i18n import LANGS, guess_lang, money, t
from ..models import AccessRequest, Order, Payment, RequestStatus
from ..notify import app_button, esc, kb, title
from sqlalchemy import select
from sqlalchemy.orm import selectinload

log = logging.getLogger("darkspace.bot")
router = Router()

LANG_LABELS = {"uz": "🇺🇿 O'zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English"}


class Reason(StatesGroup):
    waiting = State()


def parse_amount(text: str) -> tuple[int | None, str | None]:
    """ "20 000 000 бюджет ограничен" -> (20000000, "бюджет ограничен") """
    m = re.match(r"^\s*([\d][\d\s.,'’]*)(.*)$", text, re.S)
    if not m:
        return None, None
    digits = re.sub(r"\D", "", m.group(1))
    if not digits or len(digits) > 13:
        return None, None
    amount = int(digits)
    comment = m.group(2).strip(" \n-—:,.") or None
    return (amount if amount > 0 else None), comment


def language_keyboard(suggested: str):
    rows = []
    for code in sorted(LANGS, key=lambda c: c != suggested):
        label = LANG_LABELS[code] + (" ⭐" if code == suggested else "")
        rows.append([InlineKeyboardButton(text=label, callback_data=f"lang:{code}")])
    return kb(*rows)


async def send_main_menu(message: Message, telegram_id: int) -> None:
    async with SessionLocal() as session:
        actor = await resolve_actor(session, telegram_id)
        lang = actor.lang
        site = InlineKeyboardButton(text=t(lang, "btn.website"), url="https://darkspace.uz")
        if actor.is_main_admin:
            await message.answer(t(lang, "start.admin"), reply_markup=kb([app_button(lang)], [site]))
            return
        if actor.role == "company_admin":
            await message.answer(t(lang, "start.company", company=esc(actor.user.company.name)),
                                 reply_markup=kb([app_button(lang)], [site]))
            return
        if actor.role == "blocked":
            await message.answer(t(lang, "start.blocked"), reply_markup=kb([site]))
            return
        pending = await session.scalar(select(AccessRequest).where(
            AccessRequest.telegram_id == telegram_id, AccessRequest.status == RequestStatus.PENDING))
        if pending:
            await message.answer(t(lang, "start.pending", company=esc(pending.company_name)), reply_markup=kb([site]))
            return
        await message.answer(
            t(lang, "start.guest"),
            reply_markup=kb([app_button(lang, "/request", "btn.request_access")],
                            [app_button(lang, "/login", "btn.login")], [site]),
            disable_web_page_preview=True,
        )


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = message.from_user
    async with SessionLocal() as session:
        profile = await ensure_profile(session, user.id, user.first_name, user.username)
        chosen = profile.language
        await session.commit()
    if not chosen:
        suggested = guess_lang(user.language_code)
        await message.answer(f"{t(suggested, 'lang.choose')}\n\n{t(suggested, 'lang.suggested')}",
                             reply_markup=language_keyboard(suggested))
        return
    await send_main_menu(message, user.id)


@router.message(Command("lang"))
async def cmd_lang(message: Message) -> None:
    suggested = guess_lang(message.from_user.language_code)
    await message.answer(t(suggested, "lang.choose"), reply_markup=language_keyboard(suggested))


@router.message(Command("app"))
async def cmd_app(message: Message) -> None:
    async with SessionLocal() as session:
        actor = await resolve_actor(session, message.from_user.id)
    await message.answer("DarkSpace", reply_markup=kb([app_button(actor.lang)]))


@router.callback_query(F.data.startswith("lang:"))
async def on_lang(query: CallbackQuery) -> None:
    code = query.data.split(":", 1)[1]
    if code not in LANGS:
        await query.answer()
        return
    async with SessionLocal() as session:
        profile = await ensure_profile(session, query.from_user.id)
        profile.language = code
        await session.commit()
    await query.answer(t(code, "lang.saved"))
    try:
        await query.message.edit_text(t(code, "lang.saved"))
    except Exception:  # noqa: BLE001
        pass
    await send_main_menu(query.message, query.from_user.id)


# --- quick actions ------------------------------------------------------------------------

async def _finish(query: CallbackQuery, lang: str) -> None:
    await query.answer(t(lang, "done.ok"))
    try:
        await query.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass


@router.callback_query(F.data.regexp(r"^acc_ok:\d+$"))
async def on_old_approve(query: CallbackQuery) -> None:
    """Older notifications had a one-tap approve; now the admin makes up a login in the app."""
    async with SessionLocal() as session:
        actor = await resolve_actor(session, query.from_user.id)
    await query.answer()
    await query.message.answer(t(actor.lang, "ask.approve_in_app"), reply_markup=kb([app_button(actor.lang, "/requests")]))


@router.callback_query(F.data.regexp(r"^(pay_ok|price_ok|price_no|done_yes|cnt_ok|shop_ok):\d+$"))
async def on_action(query: CallbackQuery) -> None:
    action, raw_id = query.data.split(":")
    obj_id = int(raw_id)
    async with SessionLocal() as session:
        actor = await resolve_actor(session, query.from_user.id)
        try:
            if action == "pay_ok":
                await domain.approve_payment(session, actor, obj_id)
            elif action == "price_ok":
                await domain.accept_price(session, actor, obj_id)
            elif action == "price_no":
                await domain.decline_price(session, actor, obj_id)
            elif action == "done_yes":
                await domain.confirm_done(session, actor, obj_id, True, None)
            elif action == "cnt_ok":
                await domain.accept_counter(session, actor, obj_id)
            elif action == "shop_ok":
                await domain.confirm_shop_order(session, actor, obj_id)
        except DomainError as e:
            await query.answer(t(actor.lang, e.code), show_alert=True)
            return
    await _finish(query, actor.lang)


@router.callback_query(F.data.regexp(r"^(acc_no|pay_no|done_no|price_cnt|cnt_price|cnt_no|shop_no):\d+$"))
async def on_ask_reason(query: CallbackQuery, state: FSMContext) -> None:
    action, raw_id = query.data.split(":")
    obj_id = int(raw_id)
    async with SessionLocal() as session:
        actor = await resolve_actor(session, query.from_user.id)
        lang = actor.lang
        if action == "acc_no":
            req = await session.get(AccessRequest, obj_id) if actor.is_main_admin else None
            if req is None or req.status != RequestStatus.PENDING:
                await query.answer(t(lang, "err.request_state"), show_alert=True)
                return
            prompt = t(lang, "ask.reject_access", company=esc(req.company_name))
        elif action == "pay_no":
            pay = await session.get(Payment, obj_id) if actor.is_main_admin else None
            if pay is None or pay.status != "pending":
                await query.answer(t(lang, "err.payment_state"), show_alert=True)
                return
            prompt = t(lang, "ask.reject_payment", amount=money(pay.amount, lang))
        else:
            order = await session.scalar(select(Order).where(Order.id == obj_id)
                                         .options(selectinload(Order.service), selectinload(Order.items)))
            # who may answer, and in which status
            expected = {
                "done_no": ("client", "awaiting_confirmation"),
                "price_cnt": ("client", "priced"),
                "cnt_price": ("admin", "negotiation"),
                "cnt_no": ("admin", "negotiation"),
                "shop_no": ("admin", "review"),
            }[action]
            owner_ok = actor.is_main_admin if expected[0] == "admin" else (
                order is not None and order.company_id == actor.company_id)
            if order is None or not owner_ok or order.work_status != expected[1]:
                await query.answer(t(lang, "err.order_state"), show_alert=True)
                return
            service = esc(title(order, lang))
            if action == "done_no":
                prompt = t(lang, "ask.not_done", service=service)
            elif action == "price_cnt":
                prompt = t(lang, "ask.counter_amount", service=service)
            elif action == "cnt_price":
                prompt = t(lang, "ask.admin_counter_amount", order=order.id, offer=money(order.client_offer, lang))
            else:
                prompt = t(lang, "ask.cancel_reason", order=order.id)
    await state.set_state(Reason.waiting)
    await state.update_data(action=action, obj_id=obj_id, chat_id=query.message.chat.id,
                            message_id=query.message.message_id)
    await query.answer()
    await query.message.answer(prompt + "\n\n/cancel")


@router.message(Command("cancel"), StateFilter(Reason.waiting))
async def on_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    async with SessionLocal() as session:
        actor = await resolve_actor(session, message.from_user.id)
    await message.answer(t(actor.lang, "ask.cancelled"))


@router.message(StateFilter(Reason.waiting), F.text)
async def on_reason(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    text = message.text.strip()
    async with SessionLocal() as session:
        actor = await resolve_actor(session, message.from_user.id)
        try:
            if data["action"] == "acc_no":
                await domain.reject_access_request(session, actor, data["obj_id"], text)
            elif data["action"] == "pay_no":
                await domain.reject_payment(session, actor, data["obj_id"], text)
            elif data["action"] in ("price_cnt", "cnt_price"):
                amount, comment = parse_amount(text)
                if amount is None:
                    await state.set_state(Reason.waiting)
                    await state.update_data(**data)
                    await message.answer(t(actor.lang, "ask.bad_amount") + "\n\n/cancel")
                    return
                if data["action"] == "price_cnt":
                    await domain.counter_offer(session, actor, data["obj_id"], amount, comment)
                else:
                    await domain.set_price(session, actor, data["obj_id"], amount, comment)
            elif data["action"] in ("cnt_no", "shop_no"):
                await domain.cancel_order(session, actor, data["obj_id"], text)
            else:
                await domain.confirm_done(session, actor, data["obj_id"], False, text)
        except DomainError as e:
            await message.answer(t(actor.lang, "error.generic", error=t(actor.lang, e.code)))
            return
    try:
        await message.bot.edit_message_reply_markup(chat_id=data["chat_id"], message_id=data["message_id"],
                                                    reply_markup=None)
    except Exception:  # noqa: BLE001
        pass
    await message.answer(t(actor.lang, "done.ok"))


@router.message()
async def fallback(message: Message) -> None:
    await send_main_menu(message, message.from_user.id)
