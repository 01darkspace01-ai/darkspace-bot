"""Business rules. Used by both the HTTP API and the bot's quick-action buttons.

Every function checks permissions itself, commits, then sends notifications.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from . import notify
from .config import get_settings
from .models import (
    AccessRequest,
    AdminSession,
    Company,
    CompanyStatus,
    Order,
    OrderItem,
    OrderKind,
    Payment,
    PaymentStatus,
    PriceOffer,
    Product,
    RequestStatus,
    Role,
    FileBlob,
    Service,
    StoredFile,
    TgProfile,
    Urgency,
    User,
    WorkStatus,
    utcnow,
)
from .security import hash_password, verify_password
from .storage import DB_PREFIX, prepare_upload, save_bytes

MAX_AMOUNT = 10**13  # 10 trillion so'm: guards against typos and overflow


class DomainError(Exception):
    """`code` is a translation key (err.* / error.*). `status` is the HTTP status."""

    def __init__(self, code: str, status: int = 400):
        super().__init__(code)
        self.code = code
        self.status = status


@dataclass
class Upload:
    data: bytes
    filename: str
    mime: str | None = None


@dataclass
class Actor:
    telegram_id: int
    is_main_admin: bool = False
    user: User | None = None
    lang: str = "ru"
    extra: dict = field(default_factory=dict)

    @property
    def company_id(self) -> int | None:
        return self.user.company_id if self.user and self.user.is_active else None

    @property
    def role(self) -> str:
        if self.is_main_admin:
            return Role.MAIN_ADMIN
        if self.user and self.user.is_active:
            return Role.COMPANY_ADMIN
        if self.user:
            return "blocked"
        return "guest"


async def resolve_actor(session: AsyncSession, telegram_id: int) -> Actor:
    settings = get_settings()
    profile = await session.get(TgProfile, telegram_id)
    user = await session.scalar(
        select(User).where(User.telegram_id == telegram_id).options(selectinload(User.company))
    )
    signed_in_admin = await session.scalar(
        select(AdminSession.telegram_id).join(User, User.id == AdminSession.user_id)
        .where(AdminSession.telegram_id == telegram_id, User.is_active.is_(True), User.role == Role.MAIN_ADMIN)
    )
    return Actor(
        telegram_id=telegram_id,
        is_main_admin=telegram_id in settings.admin_id_set or signed_in_admin is not None,
        user=user,
        lang=(profile.language if profile and profile.language else "ru"),
    )


def require_admin(actor: Actor) -> None:
    if not actor.is_main_admin:
        raise DomainError("error.forbidden", 403)


def require_company(actor: Actor) -> int:
    if actor.company_id is None:
        raise DomainError("error.forbidden", 403)
    return actor.company_id


async def ensure_profile(
    session: AsyncSession, telegram_id: int, first_name: str | None = None, username: str | None = None
) -> TgProfile:
    profile = await session.get(TgProfile, telegram_id)
    if profile is None:
        profile = TgProfile(telegram_id=telegram_id, first_name=first_name, username=username)
        session.add(profile)
        await session.flush()
    else:
        if first_name:
            profile.first_name = first_name
        if username:
            profile.username = username
    return profile


def _store(uploads: list[Upload], **owner) -> list[StoredFile]:
    out = []
    for up in uploads:
        if not up.data:
            continue
        data, name, mime = prepare_upload(up.data, up.filename, up.mime)
        rel, mime = save_bytes(data, name, mime)
        f = StoredFile(path=rel, original_name=name[:255] or "file", mime=mime, size=len(data), **owner)
        if rel.startswith(DB_PREFIX):
            f.blob = FileBlob(data=data)
        out.append(f)
    return out


def _clean(value: str | None, limit: int = 500) -> str:
    return (value or "").strip()[:limit]


# --- access requests ----------------------------------------------------------------

async def create_access_request(session: AsyncSession, telegram_id: int, data: dict, files: list[Upload]) -> AccessRequest:
    pending = await session.scalar(
        select(AccessRequest).where(
            AccessRequest.telegram_id == telegram_id, AccessRequest.status == RequestStatus.PENDING
        )
    )
    if pending:
        raise DomainError("err.duplicate_request", 409)
    req = AccessRequest(
        telegram_id=telegram_id,
        company_name=_clean(data.get("company_name"), 255),
        inn=_clean(data.get("inn"), 32),
        sphere=_clean(data.get("sphere"), 255),
        address=_clean(data.get("address")),
        contact_name=_clean(data.get("contact_name"), 255),
        contact_position=_clean(data.get("contact_position"), 255),
        phone=_clean(data.get("phone"), 64),
    )
    if not (req.company_name and req.inn and req.contact_name and req.phone):
        raise DomainError("err.required")
    session.add(req)
    await session.flush()
    stored = _store(files, access_request_id=req.id)
    session.add_all(stored)
    await session.commit()
    await notify.access_request_created(session, req, len(stored))
    return req


LOGIN_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
MIN_PASSWORD = 6


async def _check_credentials(session: AsyncSession, login: str, password: str, user_id: int | None = None) -> str:
    """Admin-chosen login/password: login is 3-32 chars of a-z 0-9 . _ - and must be unique."""
    login = (login or "").strip().lower()
    if not LOGIN_RE.match(login):
        raise DomainError("err.login_format")
    if len(password or "") < MIN_PASSWORD or len(password) > 128:
        raise DomainError("err.password_short")
    q = select(User.id).where(User.login == login)
    if user_id is not None:
        q = q.where(User.id != user_id)
    if await session.scalar(q):
        raise DomainError("err.login_taken", 409)
    return login


async def approve_access_request(session: AsyncSession, actor: Actor, request_id: int,
                                 login: str, password: str) -> tuple[Company, User]:
    """The main admin approves a company and gives it the login and password they made up.
    The client signs in with them in the Mini App (the Telegram account is linked at sign-in)."""
    require_admin(actor)
    req = await session.get(AccessRequest, request_id)
    if req is None:
        raise DomainError("error.not_found", 404)
    if req.status != RequestStatus.PENDING:
        raise DomainError("err.request_state", 409)
    login = await _check_credentials(session, login, password)

    company = Company(
        name=req.company_name,
        inn=req.inn,
        sphere=req.sphere,
        address=req.address,
        contact_name=req.contact_name,
        contact_position=req.contact_position,
        phone=req.phone,
        status=CompanyStatus.ACTIVE,
        access_request_id=req.id,
    )
    session.add(company)
    await session.flush()

    # Documents of the request now belong to the company too
    for f in (await session.scalars(select(StoredFile).where(StoredFile.access_request_id == req.id))).all():
        f.company_id = company.id

    user = User(
        telegram_id=None,
        role=Role.COMPANY_ADMIN,
        login=login,
        password_hash=hash_password(password),
        is_active=True,
        company_id=company.id,
    )
    session.add(user)
    req.status = RequestStatus.APPROVED
    req.reviewed_at = utcnow()
    await session.commit()
    await notify.access_approved(session, req.telegram_id, company, login, password)
    return company, user


async def set_company_credentials(session: AsyncSession, actor: Actor, company_id: int, login: str,
                                  password: str | None, unlink: bool) -> User:
    """Main admin changes a company's login and/or password (and may sign out its Telegram)."""
    require_admin(actor)
    user = await session.scalar(select(User).where(User.company_id == company_id))
    if user is None:
        raise DomainError("error.not_found", 404)
    if password:
        user.login = await _check_credentials(session, login, password, user.id)
        user.password_hash = hash_password(password)
    else:
        user.login = await _check_credentials(session, login, "x" * MIN_PASSWORD, user.id)
    if unlink:
        user.telegram_id = None
    await session.commit()
    return user


async def ensure_main_admin(session: AsyncSession) -> None:
    """Create the main admin account from ADMIN_LOGIN / ADMIN_PASSWORD on first start."""
    settings = get_settings()
    login = settings.admin_login.strip().lower()
    if not login or not settings.admin_password:
        return
    if await session.scalar(select(User.id).where(User.login == login)):
        return
    session.add(User(role=Role.MAIN_ADMIN, login=login, password_hash=hash_password(settings.admin_password),
                     is_active=True, company_id=None, telegram_id=None))
    await session.commit()


async def change_password(session: AsyncSession, actor: Actor, old: str, new: str) -> None:
    """The signed-in user changes their own password."""
    if actor.is_main_admin:
        user = await session.scalar(
            select(User).join(AdminSession, AdminSession.user_id == User.id)
            .where(AdminSession.telegram_id == actor.telegram_id))
    else:
        user = actor.user if actor.company_id else None
    if user is None:
        raise DomainError("error.forbidden", 403)
    if not verify_password(old or "", user.password_hash):
        raise DomainError("err.old_password", 400)
    if len(new or "") < MIN_PASSWORD or len(new) > 128:
        raise DomainError("err.password_short")
    user.password_hash = hash_password(new)
    await session.commit()


async def logout(session: AsyncSession, actor: Actor) -> None:
    """Sign this Telegram account out (main admin session and/or company account link)."""
    admin = await session.get(AdminSession, actor.telegram_id)
    if admin is not None:
        await session.delete(admin)
    if actor.user is not None and actor.user.telegram_id == actor.telegram_id:
        actor.user.telegram_id = None
    await session.commit()


async def reject_access_request(session: AsyncSession, actor: Actor, request_id: int, reason: str) -> AccessRequest:
    require_admin(actor)
    req = await session.get(AccessRequest, request_id)
    if req is None:
        raise DomainError("error.not_found", 404)
    if req.status != RequestStatus.PENDING:
        raise DomainError("err.request_state", 409)
    req.status = RequestStatus.REJECTED
    req.reject_reason = _clean(reason, 1000) or "—"
    req.reviewed_at = utcnow()
    await session.commit()
    await notify.access_rejected(session, req)
    return req


async def login_with_password(session: AsyncSession, telegram_id: int, login: str, password: str) -> User:
    user = await session.scalar(select(User).where(User.login == login.strip().lower()))
    if user is None or not verify_password(password, user.password_hash):
        raise DomainError("err.login", 401)
    if not user.is_active:
        raise DomainError("err.company_inactive", 403)
    if user.role == Role.MAIN_ADMIN:
        # several devices may be signed in as the main admin at once
        existing = await session.get(AdminSession, telegram_id)
        if existing is None:
            session.add(AdminSession(telegram_id=telegram_id, user_id=user.id))
        else:
            existing.user_id = user.id
        await session.commit()
        return user
    if user.telegram_id != telegram_id:
        other = await session.scalar(select(User).where(User.telegram_id == telegram_id))
        if other is not None and other.id != user.id:
            if other.is_active:
                raise DomainError("err.tg_bound", 409)
            other.telegram_id = None  # free the Telegram ID from a closed account
            await session.flush()
        user.telegram_id = telegram_id
    await session.commit()
    return user


# --- orders -----------------------------------------------------------------------------

def _order_query():
    return select(Order).options(
        selectinload(Order.company),
        selectinload(Order.service),
        selectinload(Order.payments).selectinload(Payment.files),
        selectinload(Order.files),
        selectinload(Order.items),
        selectinload(Order.offers),
    )


async def get_order(session: AsyncSession, actor: Actor, order_id: int) -> Order:
    order = await session.scalar(_order_query().where(Order.id == order_id).execution_options(populate_existing=True))
    if order is None:
        raise DomainError("error.not_found", 404)
    if not actor.is_main_admin and order.company_id != actor.company_id:
        raise DomainError("error.not_found", 404)
    return order


async def create_order(
    session: AsyncSession, actor: Actor, service_id: int, description: str, urgency: str, files: list[Upload]
) -> Order:
    company_id = require_company(actor)
    service = await session.get(Service, service_id)
    if service is None:
        raise DomainError("error.not_found", 404)
    description = _clean(description, 5000)
    if not description:
        raise DomainError("err.required")
    order = Order(
        company_id=company_id,
        kind=OrderKind.SERVICE,
        service_id=service.id,
        description=description,
        urgency=Urgency.URGENT if urgency == Urgency.URGENT else Urgency.NORMAL,
        work_status=WorkStatus.REVIEW,
    )
    session.add(order)
    await session.flush()
    session.add_all(_store(files, order_id=order.id, company_id=company_id))
    await session.commit()
    order = await get_order(session, actor, order.id)
    await notify.order_created(session, order)
    return order


def _check_amount(amount) -> int:
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0 or amount > MAX_AMOUNT:
        raise DomainError("err.amount")
    return amount


def _close_open_offer(order: Order, result: str) -> None:
    """Mark the latest still-open offer (the one being answered) with its outcome."""
    for offer in reversed(order.offers):
        if offer.result is None:
            offer.result = result
            return


def _service_order(order: Order) -> Order:
    if order.kind != OrderKind.SERVICE:
        raise DomainError("err.order_state", 409)
    return order


async def set_price(session: AsyncSession, actor: Actor, order_id: int, price: int, comment: str | None) -> Order:
    """DarkSpace names its price. From "negotiation" this is DarkSpace's counter-offer."""
    require_admin(actor)
    order = _service_order(await get_order(session, actor, order_id))
    if order.work_status not in (WorkStatus.REVIEW, WorkStatus.PRICED, WorkStatus.NEGOTIATION):
        raise DomainError("err.order_state", 409)
    price = _check_amount(price)
    counter = order.work_status == WorkStatus.NEGOTIATION
    _close_open_offer(order, "countered")
    comment = _clean(comment, 2000) or None
    order.price = price
    order.admin_comment = comment
    order.client_offer = None
    order.work_status = WorkStatus.PRICED
    order.price_set_at = utcnow()
    order.offers.append(PriceOffer(by="admin", amount=price, comment=comment))
    await session.commit()
    await notify.price_set(session, order, counter=counter)
    return order


async def _company_order(session: AsyncSession, actor: Actor, order_id: int) -> Order:
    require_company(actor)
    return await get_order(session, actor, order_id)


async def accept_price(session: AsyncSession, actor: Actor, order_id: int) -> Order:
    order = _service_order(await _company_order(session, actor, order_id))
    if order.work_status != WorkStatus.PRICED:
        raise DomainError("err.order_state", 409)
    _close_open_offer(order, "accepted")
    order.work_status = WorkStatus.IN_PROGRESS  # the debt appears now
    order.accepted_at = utcnow()
    order.agreed_by = "client"
    await session.commit()
    await notify.price_accepted(session, order)
    return order


async def counter_offer(session: AsyncSession, actor: Actor, order_id: int, amount: int, comment: str | None) -> Order:
    """The client proposes their own price instead of DarkSpace's."""
    order = _service_order(await _company_order(session, actor, order_id))
    if order.work_status != WorkStatus.PRICED:
        raise DomainError("err.order_state", 409)
    amount = _check_amount(amount)
    if amount == order.price:
        raise DomainError("err.same_price")
    _close_open_offer(order, "countered")
    comment = _clean(comment, 2000) or None
    order.client_offer = amount
    order.work_status = WorkStatus.NEGOTIATION
    order.offers.append(PriceOffer(by="client", amount=amount, comment=comment))
    await session.commit()
    await notify.counter_offered(session, order, comment)
    return order


async def accept_counter(session: AsyncSession, actor: Actor, order_id: int) -> Order:
    """DarkSpace agrees to the client's price."""
    require_admin(actor)
    order = _service_order(await get_order(session, actor, order_id))
    if order.work_status != WorkStatus.NEGOTIATION or not order.client_offer:
        raise DomainError("err.order_state", 409)
    _close_open_offer(order, "accepted")
    order.price = order.client_offer
    order.client_offer = None
    order.work_status = WorkStatus.IN_PROGRESS  # the debt appears now, at the agreed price
    order.accepted_at = utcnow()
    order.agreed_by = "admin"
    await session.commit()
    await notify.counter_accepted(session, order)
    return order


async def decline_price(session: AsyncSession, actor: Actor, order_id: int) -> Order:
    order = _service_order(await _company_order(session, actor, order_id))
    if order.work_status != WorkStatus.PRICED:
        raise DomainError("err.order_state", 409)
    _close_open_offer(order, "declined")
    order.work_status = WorkStatus.CANCELLED
    order.cancelled_at = utcnow()
    order.cancelled_by = "client"
    await session.commit()
    await notify.price_declined(session, order)
    return order


async def cancel_order(session: AsyncSession, actor: Actor, order_id: int, reason: str | None) -> Order:
    """Admin: cancel a request that is still being agreed (or a shop order, returning stock).
    Client: withdraw a shop order that DarkSpace has not confirmed yet."""
    order = await get_order(session, actor, order_id)
    if actor.is_main_admin:
        allowed = (WorkStatus.REVIEW, WorkStatus.PRICED, WorkStatus.NEGOTIATION)
        if order.kind == OrderKind.PRODUCT:
            allowed = (WorkStatus.REVIEW, WorkStatus.IN_PROGRESS)
        by = "admin"
    else:
        require_company(actor)
        if order.kind != OrderKind.PRODUCT:
            raise DomainError("err.order_state", 409)
        allowed = (WorkStatus.REVIEW,)
        by = "client"
    if order.work_status not in allowed:
        raise DomainError("err.order_state", 409)
    if order.stock_taken:
        await _return_stock(session, order)
    _close_open_offer(order, "declined")
    order.work_status = WorkStatus.CANCELLED
    order.cancelled_at = utcnow()
    order.cancelled_by = by
    order.cancel_reason = _clean(reason, 1000) or None
    order.client_offer = None
    await session.commit()
    await notify.order_cancelled(session, order)
    return order


async def mark_completed(session: AsyncSession, actor: Actor, order_id: int) -> Order:
    require_admin(actor)
    order = await get_order(session, actor, order_id)
    if order.work_status != WorkStatus.IN_PROGRESS:
        raise DomainError("err.order_state", 409)
    order.work_status = WorkStatus.AWAITING
    order.completed_at = utcnow()
    await session.commit()
    await notify.ask_done(session, order)
    return order


async def confirm_done(session: AsyncSession, actor: Actor, order_id: int, ok: bool, comment: str | None) -> Order:
    order = await _company_order(session, actor, order_id)
    if order.work_status != WorkStatus.AWAITING:
        raise DomainError("err.order_state", 409)
    if ok:
        order.work_status = WorkStatus.DONE
        order.confirmed_at = utcnow()
        await session.commit()
        await notify.confirmed_done(session, order)
    else:
        comment = _clean(comment, 2000)
        if not comment:
            raise DomainError("err.required")
        order.work_status = WorkStatus.IN_PROGRESS
        order.decline_comment = comment
        order.completed_at = None
        await session.commit()
        await notify.not_done(session, order)
    return order


# --- shop ---------------------------------------------------------------------------------

MAX_QTY = 10_000


async def create_shop_order(session: AsyncSession, actor: Actor, items: list[tuple[int, int]], comment: str | None) -> Order:
    """Cart checkout. Prices are fixed: the total is known at once; stock is checked now and
    taken when DarkSpace confirms the order."""
    company_id = require_company(actor)
    wanted: dict[int, int] = {}
    for product_id, qty in items:
        if not isinstance(qty, int) or qty <= 0 or qty > MAX_QTY:
            raise DomainError("err.qty")
        wanted[product_id] = wanted.get(product_id, 0) + qty
    if not wanted:
        raise DomainError("err.cart_empty")
    products = {p.id: p for p in (await session.scalars(select(Product).where(Product.id.in_(wanted)))).all()}
    order = Order(company_id=company_id, kind=OrderKind.PRODUCT, description=_clean(comment, 2000),
                  work_status=WorkStatus.REVIEW)
    total = 0
    for product_id, qty in wanted.items():
        p = products.get(product_id)
        if p is None or not p.is_active:
            raise DomainError("err.product_unavailable", 409)
        if qty > p.stock:
            raise DomainError("err.stock", 409)
        total += p.price * qty
        order.items.append(OrderItem(product_id=p.id, icon=p.icon, name_ru=p.name_ru, name_uz=p.name_uz,
                                     name_en=p.name_en, price=p.price, qty=qty))
    order.price = _check_amount(total)
    session.add(order)
    await session.commit()
    order = await get_order(session, actor, order.id)
    await notify.shop_order_created(session, order)
    return order


async def confirm_shop_order(session: AsyncSession, actor: Actor, order_id: int) -> Order:
    """DarkSpace confirms the goods are available: stock is taken and the debt appears."""
    require_admin(actor)
    order = await get_order(session, actor, order_id)
    if order.kind != OrderKind.PRODUCT or order.work_status != WorkStatus.REVIEW:
        raise DomainError("err.order_state", 409)
    ids = [i.product_id for i in order.items if i.product_id]
    products = {p.id: p for p in (await session.scalars(
        select(Product).where(Product.id.in_(ids or [0])).with_for_update())).all()}
    for item in order.items:
        p = products.get(item.product_id)
        if p is None or p.stock < item.qty:
            raise DomainError("err.stock", 409)
    for item in order.items:
        products[item.product_id].stock -= item.qty
    order.stock_taken = True
    order.work_status = WorkStatus.IN_PROGRESS
    order.accepted_at = utcnow()
    order.agreed_by = "client"
    await session.commit()
    await notify.shop_order_confirmed(session, order)
    return order


async def _return_stock(session: AsyncSession, order: Order) -> None:
    ids = [i.product_id for i in order.items if i.product_id]
    products = {p.id: p for p in (await session.scalars(select(Product).where(Product.id.in_(ids or [0])))).all()}
    for item in order.items:
        if item.product_id in products:
            products[item.product_id].stock += item.qty
    order.stock_taken = False


async def save_product(session: AsyncSession, actor: Actor, product_id: int | None, data: dict,
                       photo: Upload | None, remove_photo: bool = False) -> Product:
    require_admin(actor)
    if product_id is None:
        product = Product(icon="package")
        session.add(product)
    else:
        product = await session.get(Product, product_id)
        if product is None:
            raise DomainError("error.not_found", 404)
    name_ru = _clean(data.get("name_ru"), 255)
    if not name_ru:
        raise DomainError("err.required")
    product.name_ru = name_ru
    product.name_uz = _clean(data.get("name_uz"), 255)
    product.name_en = _clean(data.get("name_en"), 255)
    for lang in ("ru", "uz", "en"):
        setattr(product, f"description_{lang}", _clean(data.get(f"description_{lang}"), 2000))
    product.price = _check_amount(data.get("price"))
    stock = data.get("stock")
    if not isinstance(stock, int) or stock < 0 or stock > 10**7:
        raise DomainError("err.qty")
    product.stock = stock
    product.is_active = bool(data.get("is_active", True))
    if remove_photo:
        product.photo_file_id = None
    if photo is not None and photo.data:
        stored = _store([photo])
        session.add_all(stored)
        await session.flush()
        product.photo_file_id = stored[0].id
    await session.commit()
    return product


# --- payments ---------------------------------------------------------------------------

async def create_payment(session: AsyncSession, actor: Actor, order_id: int, amount: int, receipt: Upload) -> Payment:
    order = await _company_order(session, actor, order_id)
    if order.work_status not in WorkStatus.BILLABLE:
        raise DomainError("err.order_state", 409)
    if not isinstance(amount, int) or amount <= 0 or amount > MAX_AMOUNT:
        raise DomainError("err.amount")
    if not receipt.data:
        raise DomainError("err.required")
    payment = Payment(order_id=order.id, company_id=order.company_id, amount=amount)
    session.add(payment)
    await session.flush()
    session.add_all(_store([receipt], payment_id=payment.id, order_id=order.id, company_id=order.company_id))
    await session.commit()
    payment = await get_payment(session, actor, payment.id)
    await notify.receipt_uploaded(session, payment)
    return payment


async def get_payment(session: AsyncSession, actor: Actor, payment_id: int) -> Payment:
    payment = await session.scalar(
        select(Payment)
        .where(Payment.id == payment_id)
        .options(
            selectinload(Payment.files),
            selectinload(Payment.order).selectinload(Order.service),
            selectinload(Payment.order).selectinload(Order.company),
            selectinload(Payment.order).selectinload(Order.items),
        )
        .execution_options(populate_existing=True)
    )
    if payment is None or (not actor.is_main_admin and payment.company_id != actor.company_id):
        raise DomainError("error.not_found", 404)
    return payment


async def approve_payment(session: AsyncSession, actor: Actor, payment_id: int) -> Payment:
    require_admin(actor)
    payment = await get_payment(session, actor, payment_id)
    if payment.status != PaymentStatus.PENDING:
        raise DomainError("err.payment_state", 409)
    payment.status = PaymentStatus.APPROVED
    payment.reviewed_at = utcnow()
    await session.commit()
    await notify.payment_approved(session, payment)
    return payment


async def reject_payment(session: AsyncSession, actor: Actor, payment_id: int, reason: str) -> Payment:
    require_admin(actor)
    payment = await get_payment(session, actor, payment_id)
    if payment.status != PaymentStatus.PENDING:
        raise DomainError("err.payment_state", 409)
    payment.status = PaymentStatus.REJECTED
    payment.reject_reason = _clean(reason, 1000) or "—"
    payment.reviewed_at = utcnow()
    await session.commit()
    await notify.payment_rejected(session, payment)
    return payment


# --- companies --------------------------------------------------------------------------

TERMINATION_REASONS = ("expired", "debt", "agreement", "other")


async def terminate_company(
    session: AsyncSession, actor: Actor, company_id: int, when: datetime | None, reason: str, comment: str | None
) -> Company:
    require_admin(actor)
    company = await session.get(Company, company_id, options=[selectinload(Company.users)])
    if company is None:
        raise DomainError("error.not_found", 404)
    if company.status != CompanyStatus.ACTIVE:
        raise DomainError("err.company_inactive", 409)
    company.status = CompanyStatus.TERMINATED
    company.terminated_at = when or utcnow()
    company.termination_reason = reason if reason in TERMINATION_REASONS else "other"
    company.termination_comment = _clean(comment, 2000) or None
    for user in company.users:
        user.is_active = False  # disabled, never deleted: all history stays
    await session.commit()
    await notify.terminated(session, company)
    return company


async def restore_company(session: AsyncSession, actor: Actor, company_id: int, new_credentials: bool,
                          login: str | None = None, password: str | None = None
                          ) -> tuple[Company, str | None, str | None]:
    """Give access back: with the old login and password, or with new ones the main admin made up."""
    require_admin(actor)
    company = await session.get(Company, company_id, options=[selectinload(Company.users)])
    if company is None:
        raise DomainError("error.not_found", 404)
    if company.status != CompanyStatus.TERMINATED:
        raise DomainError("err.order_state", 409)
    user = company.users[0] if company.users else None
    if user is None or new_credentials:
        login = await _check_credentials(session, login or "", password or "", user.id if user else None)
    company.status = CompanyStatus.ACTIVE
    company.terminated_at = None
    company.termination_reason = None
    company.termination_comment = None
    if user is None:
        user = User(role=Role.COMPANY_ADMIN, company_id=company.id, login=login, password_hash="")
        session.add(user)
        new_credentials = True
    if new_credentials:
        user.login = login
        user.password_hash = hash_password(password)
    else:
        login = password = None
    if user.telegram_id is not None:
        clash = await session.scalar(
            select(User).where(User.telegram_id == user.telegram_id, User.id != user.id, User.is_active.is_(True))
        )
        if clash:
            user.telegram_id = None
    user.is_active = True
    await session.commit()
    await notify.restored(session, company, user, login, password)
    return company, login, password
