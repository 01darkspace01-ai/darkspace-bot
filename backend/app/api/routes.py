from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .. import domain, queries
from ..db import get_session
from ..domain import Actor, DomainError, require_admin, require_company
from ..i18n import LANGS
from ..models import (
    AccessRequest,
    AdminSession,
    Company,
    Order,
    Payment,
    PaymentStatus,
    Product,
    RequestStatus,
    Service,
    StoredFile,
    TgProfile,
    User,
)
from ..security import signed_file_url, verify_file_signature
from ..serialize_items import item_out
from ..serialize import company_out, file_out, order_out, payment_out, product_out, request_out, service_out
from ..storage import read_bytes
from .deps import current_actor, read_uploads

router = APIRouter(prefix="/api")


# --- me / auth --------------------------------------------------------------------------

@router.get("/me")
async def me(actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    profile = await session.get(TgProfile, actor.telegram_id)
    data = {
        "telegram_id": actor.telegram_id,
        "role": actor.role,
        "language": profile.language if profile else "ru",
        "theme": profile.theme if profile else "auto",
        "company": None,
        "login": None,
        "pending_request": None,
    }
    if actor.user and actor.user.company:
        data["company"] = {"id": actor.user.company.id, "name": actor.user.company.name,
                           "status": actor.user.company.status}
        data["login"] = actor.user.login if actor.user.is_active else None
    admin_session = await session.get(AdminSession, actor.telegram_id)
    data["signed_in"] = admin_session is not None or (actor.user is not None and actor.user.is_active)
    if admin_session is not None:
        admin_user = await session.get(User, admin_session.user_id)
        data["login"] = admin_user.login if admin_user else None
    if actor.role == "guest":
        req = await session.scalar(
            select(AccessRequest).where(AccessRequest.telegram_id == actor.telegram_id)
            .order_by(AccessRequest.created_at.desc())
        )
        if req:
            data["pending_request"] = {"id": req.id, "status": req.status, "company_name": req.company_name,
                                       "reject_reason": req.reject_reason}
    return data


class SettingsIn(BaseModel):
    language: str | None = None
    theme: str | None = None


@router.patch("/me/settings")
async def update_settings(body: SettingsIn, actor: Actor = Depends(current_actor),
                          session: AsyncSession = Depends(get_session)):
    profile = await session.get(TgProfile, actor.telegram_id)
    if body.language in LANGS:
        profile.language = body.language
    if body.theme in ("light", "dark", "auto"):
        profile.theme = body.theme
    await session.commit()
    return {"language": profile.language, "theme": profile.theme}


class LoginIn(BaseModel):
    login: str = Field(max_length=64)
    password: str = Field(max_length=128)


@router.post("/auth/login")
async def login(body: LoginIn, actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    await domain.login_with_password(session, actor.telegram_id, body.login, body.password)
    return {"ok": True}


@router.post("/auth/logout")
async def logout(actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    await domain.logout(session, actor)
    return {"ok": True}


class PasswordIn(BaseModel):
    old: str = Field(max_length=128)
    new: str = Field(max_length=128)


@router.post("/auth/password")
async def change_password(body: PasswordIn, actor: Actor = Depends(current_actor),
                          session: AsyncSession = Depends(get_session)):
    await domain.change_password(session, actor, body.old, body.new)
    return {"ok": True}


# --- catalog ----------------------------------------------------------------------------

@router.get("/services")
async def services(actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    rows = (await session.scalars(select(Service).order_by(Service.sort))).all()
    return [service_out(s) for s in rows]


# --- access requests --------------------------------------------------------------------

@router.post("/access-requests")
async def create_access_request(
    company_name: str = Form(...), inn: str = Form(...), sphere: str = Form(""), address: str = Form(""),
    contact_name: str = Form(...), contact_position: str = Form(""), phone: str = Form(...),
    files: list[UploadFile] | None = File(default=None),
    actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session),
):
    if actor.role != "guest":
        raise DomainError("err.request_state", 409)
    req = await domain.create_access_request(session, actor.telegram_id, {
        "company_name": company_name, "inn": inn, "sphere": sphere, "address": address,
        "contact_name": contact_name, "contact_position": contact_position, "phone": phone,
    }, await read_uploads(files))
    return request_out(req)


@router.get("/access-requests")
async def list_access_requests(status: str | None = None, actor: Actor = Depends(current_actor),
                               session: AsyncSession = Depends(get_session)):
    require_admin(actor)
    q = select(AccessRequest).order_by(AccessRequest.created_at.desc())
    if status:
        q = q.where(AccessRequest.status == status)
    reqs = (await session.scalars(q.limit(200))).all()
    files = (await session.scalars(
        select(StoredFile).where(StoredFile.access_request_id.in_([r.id for r in reqs] or [0]))
    )).all()
    by_req: dict[int, list] = {}
    for f in files:
        by_req.setdefault(f.access_request_id, []).append(f)
    return [request_out(r, by_req.get(r.id)) for r in reqs]


class ReasonIn(BaseModel):
    reason: str = Field(default="", max_length=2000)


class CredentialsIn(BaseModel):
    login: str = Field(max_length=64)
    password: str = Field(max_length=128)


@router.post("/access-requests/{request_id}/approve")
async def approve_access_request(request_id: int, body: CredentialsIn, actor: Actor = Depends(current_actor),
                                 session: AsyncSession = Depends(get_session)):
    company, user = await domain.approve_access_request(session, actor, request_id, body.login, body.password)
    return {"company_id": company.id, "login": user.login, "telegram_linked": user.telegram_id is not None}


@router.post("/access-requests/{request_id}/reject")
async def reject_access_request(request_id: int, body: ReasonIn, actor: Actor = Depends(current_actor),
                                session: AsyncSession = Depends(get_session)):
    req = await domain.reject_access_request(session, actor, request_id, body.reason)
    return request_out(req)


# --- company admin: home ----------------------------------------------------------------

@router.get("/home")
async def company_home(actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    company_id = require_company(actor)
    balance = await queries.company_balance(session, company_id)
    orders = (await session.scalars(
        select(Order).where(Order.company_id == company_id)
        .options(selectinload(Order.company), selectinload(Order.payments), selectinload(Order.items))
        .order_by(Order.created_at.desc())
    )).all()
    active = [o for o in orders if o.work_status in ("review", "priced", "in_progress", "awaiting_confirmation")]
    return {"balance": balance.as_dict(), "active_orders": [order_out(o) for o in active]}


# --- orders -----------------------------------------------------------------------------

@router.get("/orders")
async def list_orders(status: str | None = None, company_id: int | None = None, payment: str | None = None,
                      actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    q = select(Order).options(selectinload(Order.company), selectinload(Order.payments), selectinload(Order.items)).order_by(Order.created_at.desc())
    if actor.is_main_admin:
        if company_id:
            q = q.where(Order.company_id == company_id)
    else:
        q = q.where(Order.company_id == require_company(actor))
    if status:
        q = q.where(Order.work_status.in_(status.split(",")))
    rows = [order_out(o) for o in (await session.scalars(q.limit(500))).all()]
    if payment:
        rows = [r for r in rows if r["payment_status"] in payment.split(",")]
    return rows


@router.post("/orders")
async def create_order(
    service_id: int = Form(...), description: str = Form(...), urgency: str = Form("normal"),
    files: list[UploadFile] | None = File(default=None),
    actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session),
):
    order = await domain.create_order(session, actor, service_id, description, urgency, await read_uploads(files))
    return order_out(order, full=True)


@router.get("/orders/{order_id}")
async def get_order(order_id: int, actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    return order_out(await domain.get_order(session, actor, order_id), full=True)


class PriceIn(BaseModel):
    price: int = Field(gt=0)
    comment: str | None = Field(default=None, max_length=2000)


@router.post("/orders/{order_id}/price")
async def set_price(order_id: int, body: PriceIn, actor: Actor = Depends(current_actor),
                    session: AsyncSession = Depends(get_session)):
    await domain.set_price(session, actor, order_id, body.price, body.comment)
    return order_out(await domain.get_order(session, actor, order_id), full=True)


async def _order_action(fn, order_id: int, actor: Actor, session: AsyncSession):
    await fn(session, actor, order_id)
    return order_out(await domain.get_order(session, actor, order_id), full=True)


@router.post("/orders/{order_id}/accept")
async def accept_price(order_id: int, actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    return await _order_action(domain.accept_price, order_id, actor, session)


@router.post("/orders/{order_id}/decline")
async def decline_price(order_id: int, actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    return await _order_action(domain.decline_price, order_id, actor, session)


@router.post("/orders/{order_id}/complete")
async def mark_completed(order_id: int, actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    return await _order_action(domain.mark_completed, order_id, actor, session)


class ConfirmIn(BaseModel):
    ok: bool
    comment: str | None = Field(default=None, max_length=2000)


@router.post("/orders/{order_id}/confirm")
async def confirm_done(order_id: int, body: ConfirmIn, actor: Actor = Depends(current_actor),
                       session: AsyncSession = Depends(get_session)):
    await domain.confirm_done(session, actor, order_id, body.ok, body.comment)
    return order_out(await domain.get_order(session, actor, order_id), full=True)


@router.post("/orders/{order_id}/payments")
async def create_payment(order_id: int, amount: int = Form(...), receipt: UploadFile = File(...),
                         actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    uploads = await read_uploads([receipt])
    if not uploads:
        raise DomainError("err.required")
    await domain.create_payment(session, actor, order_id, amount, uploads[0])
    return order_out(await domain.get_order(session, actor, order_id), full=True)


# --- payments (receipts queue) ----------------------------------------------------------

@router.get("/payments")
async def list_payments(status: str | None = PaymentStatus.PENDING, company_id: int | None = None,
                        actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    q = (select(Payment).options(selectinload(Payment.files),
                                 selectinload(Payment.order).selectinload(Order.company),
                                 selectinload(Payment.order).selectinload(Order.items))
         .order_by(Payment.uploaded_at.desc()))
    if actor.is_main_admin:
        if company_id:
            q = q.where(Payment.company_id == company_id)
    else:
        q = q.where(Payment.company_id == require_company(actor))
    if status and status != "all":
        q = q.where(Payment.status == status)
    out = []
    for p in (await session.scalars(q.limit(500))).all():
        d = payment_out(p)
        d["company"] = p.order.company.name
        d["service_id"] = p.order.service_id
        d["kind"] = p.order.kind
        d["items"] = [item_out(i) for i in p.order.items]
        d["order_price"] = p.order.price
        out.append(d)
    return out


@router.post("/payments/{payment_id}/approve")
async def approve_payment(payment_id: int, actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    return payment_out(await domain.approve_payment(session, actor, payment_id))


@router.post("/payments/{payment_id}/reject")
async def reject_payment(payment_id: int, body: ReasonIn, actor: Actor = Depends(current_actor),
                         session: AsyncSession = Depends(get_session)):
    return payment_out(await domain.reject_payment(session, actor, payment_id, body.reason))


# --- companies --------------------------------------------------------------------------

@router.get("/companies")
async def list_companies(actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    require_admin(actor)
    return [company_out(c, b, a) for c, b, a in await queries.list_companies(session)]


@router.get("/companies/{company_id}")
async def get_company(company_id: int, actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    require_admin(actor)
    company = await session.get(Company, company_id, options=[selectinload(Company.users)])
    if company is None:
        raise DomainError("error.not_found", 404)
    balance = await queries.company_balance(session, company_id)
    attention = (await queries.attention_counts(session)).get(company_id, 0)
    orders = (await session.scalars(
        select(Order).where(Order.company_id == company_id)
        .options(selectinload(Order.company), selectinload(Order.payments), selectinload(Order.items)).order_by(Order.created_at.desc())
    )).all()
    payments = (await session.scalars(
        select(Payment).where(Payment.company_id == company_id).options(selectinload(Payment.files))
        .order_by(Payment.uploaded_at.desc())
    )).all()
    docs = []
    if company.access_request_id:
        docs = (await session.scalars(
            select(StoredFile).where(StoredFile.access_request_id == company.access_request_id)
        )).all()
    user = company.users[0] if company.users else None
    data = company_out(company, balance, attention)
    data.update({
        "login": user.login if user else None,
        "telegram_linked": bool(user and user.telegram_id),
        "orders": [order_out(o) for o in orders],
        "payments": [payment_out(p) for p in payments],
        "documents": [file_out(f) for f in docs],
    })
    return data


class TerminateIn(BaseModel):
    date: datetime | None = None
    reason: str = "other"
    comment: str | None = Field(default=None, max_length=2000)


@router.post("/companies/{company_id}/terminate")
async def terminate_company(company_id: int, body: TerminateIn, actor: Actor = Depends(current_actor),
                            session: AsyncSession = Depends(get_session)):
    await domain.terminate_company(session, actor, company_id, body.date, body.reason, body.comment)
    return {"ok": True}


class RestoreIn(BaseModel):
    new_credentials: bool = False
    login: str | None = Field(default=None, max_length=64)
    password: str | None = Field(default=None, max_length=128)


@router.post("/companies/{company_id}/restore")
async def restore_company(company_id: int, body: RestoreIn, actor: Actor = Depends(current_actor),
                          session: AsyncSession = Depends(get_session)):
    _, login, password = await domain.restore_company(session, actor, company_id, body.new_credentials,
                                                      body.login, body.password)
    # New credentials are shown once to the admin in case the client's Telegram is not linked
    return {"ok": True, "login": login, "password": password}


class CompanyCredentialsIn(BaseModel):
    login: str = Field(max_length=64)
    password: str | None = Field(default=None, max_length=128)
    unlink: bool = False


@router.post("/companies/{company_id}/credentials")
async def set_company_credentials(company_id: int, body: CompanyCredentialsIn, actor: Actor = Depends(current_actor),
                                  session: AsyncSession = Depends(get_session)):
    user = await domain.set_company_credentials(session, actor, company_id, body.login, body.password, body.unlink)
    return {"login": user.login, "telegram_linked": user.telegram_id is not None}


# --- dashboard & calendar ---------------------------------------------------------------

@router.get("/admin/counts")
async def admin_counts(actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    """Badges for the admin navigation."""
    require_admin(actor)
    receipts = await session.scalar(select(func.count()).select_from(Payment).where(Payment.status == PaymentStatus.PENDING))
    requests = await session.scalar(
        select(func.count()).select_from(AccessRequest).where(AccessRequest.status == RequestStatus.PENDING))
    review = await session.scalar(select(func.count()).select_from(Order)
                                  .where(Order.work_status.in_(("review", "negotiation"))))
    return {"receipts": receipts or 0, "requests": requests or 0, "orders_review": review or 0}


@router.get("/dashboard")
async def dashboard(year: int | None = None, actor: Actor = Depends(current_actor),
                    session: AsyncSession = Depends(get_session)):
    require_admin(actor)
    data = await queries.dashboard(session, year or queries.default_period()[0])
    data["recent_orders"] = [order_out(o) for o in data["recent_orders"]]
    for item in data["attention"]:
        item["at"] = item["at"].isoformat() if item["at"] else None
    return data


@router.get("/calendar")
async def calendar(year: int | None = None, month: int | None = None, company_id: int | None = None,
                   actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    if not actor.is_main_admin:
        company_id = require_company(actor)
    y, m = queries.default_period()
    year, month = year or y, month or m
    if not (1 <= month <= 12 and 2000 <= year <= 2100):
        raise HTTPException(400, "bad period")
    data = await queries.calendar(session, year, month, company_id)
    for e in data["events"]:
        e["at"] = e["at"].isoformat()
    return data


# --- price negotiation ------------------------------------------------------------------

class CounterIn(BaseModel):
    amount: int = Field(gt=0)
    comment: str | None = Field(default=None, max_length=2000)


@router.post("/orders/{order_id}/counter")
async def counter_offer(order_id: int, body: CounterIn, actor: Actor = Depends(current_actor),
                        session: AsyncSession = Depends(get_session)):
    await domain.counter_offer(session, actor, order_id, body.amount, body.comment)
    return order_out(await domain.get_order(session, actor, order_id), full=True)


@router.post("/orders/{order_id}/accept-counter")
async def accept_counter(order_id: int, actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    return await _order_action(domain.accept_counter, order_id, actor, session)


@router.post("/orders/{order_id}/cancel")
async def cancel_order(order_id: int, body: ReasonIn, actor: Actor = Depends(current_actor),
                       session: AsyncSession = Depends(get_session)):
    await domain.cancel_order(session, actor, order_id, body.reason)
    return order_out(await domain.get_order(session, actor, order_id), full=True)


# --- shop -----------------------------------------------------------------------------------

@router.get("/products")
async def list_products(actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    if not actor.is_main_admin:
        require_company(actor)
    q = select(Product).order_by(Product.sort, Product.id)
    if not actor.is_main_admin:
        q = q.where(Product.is_active.is_(True))
    return [product_out(p) for p in (await session.scalars(q)).all()]


async def _save_product(product_id, name_ru, name_uz, name_en, description_ru, description_uz, description_en,
                        price, stock, is_active, remove_photo, photo, actor, session):
    uploads = await read_uploads([photo] if photo else None)
    product = await domain.save_product(session, actor, product_id, {
        "name_ru": name_ru, "name_uz": name_uz, "name_en": name_en,
        "description_ru": description_ru, "description_uz": description_uz, "description_en": description_en,
        "price": price, "stock": stock, "is_active": is_active,
    }, uploads[0] if uploads else None, remove_photo)
    return product_out(product)


@router.post("/products")
async def create_product(
    name_ru: str = Form(...), name_uz: str = Form(""), name_en: str = Form(""),
    description_ru: str = Form(""), description_uz: str = Form(""), description_en: str = Form(""),
    price: int = Form(...), stock: int = Form(...), is_active: bool = Form(True),
    photo: UploadFile | None = File(default=None),
    actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session),
):
    return await _save_product(None, name_ru, name_uz, name_en, description_ru, description_uz, description_en,
                               price, stock, is_active, False, photo, actor, session)


@router.post("/products/{product_id}")
async def update_product(
    product_id: int,
    name_ru: str = Form(...), name_uz: str = Form(""), name_en: str = Form(""),
    description_ru: str = Form(""), description_uz: str = Form(""), description_en: str = Form(""),
    price: int = Form(...), stock: int = Form(...), is_active: bool = Form(True), remove_photo: bool = Form(False),
    photo: UploadFile | None = File(default=None),
    actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session),
):
    return await _save_product(product_id, name_ru, name_uz, name_en, description_ru, description_uz, description_en,
                               price, stock, is_active, remove_photo, photo, actor, session)


class CartItemIn(BaseModel):
    product_id: int
    qty: int = Field(gt=0, le=10_000)


class ShopOrderIn(BaseModel):
    items: list[CartItemIn] = Field(min_length=1, max_length=100)
    comment: str | None = Field(default=None, max_length=2000)


@router.post("/shop/orders")
async def create_shop_order(body: ShopOrderIn, actor: Actor = Depends(current_actor),
                            session: AsyncSession = Depends(get_session)):
    order = await domain.create_shop_order(session, actor, [(i.product_id, i.qty) for i in body.items], body.comment)
    return order_out(order, full=True)


@router.post("/orders/{order_id}/approve")
async def confirm_shop_order(order_id: int, actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    return await _order_action(domain.confirm_shop_order, order_id, actor, session)


# --- files (private) --------------------------------------------------------------------

async def _check_file_access(session: AsyncSession, actor: Actor, f: StoredFile) -> None:
    if actor.is_main_admin:
        return
    if f.company_id is not None and f.company_id == actor.company_id:
        return
    # product photos are visible to every client with access
    if actor.company_id is not None and await session.scalar(select(Product.id).where(Product.photo_file_id == f.id)):
        return
    raise DomainError("error.not_found", 404)


def _file_response(f: StoredFile, data: bytes, cache: str) -> Response:
    return Response(data, media_type=f.mime, headers={
        "Cache-Control": cache,
        "Content-Disposition": f"inline; filename*=UTF-8''{quote(f.original_name)}",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/files/{file_id}")
async def get_file(file_id: int, actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    f = await session.get(StoredFile, file_id)
    if f is None:
        raise DomainError("error.not_found", 404)
    await _check_file_access(session, actor, f)
    try:
        data = await read_bytes(session, f)
    except FileNotFoundError:
        raise DomainError("error.not_found", 404)
    return _file_response(f, data, "private, max-age=3600")


@router.get("/files/{file_id}/link")
async def file_link(file_id: int, actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)):
    """A short-lived link that opens the file outside the Mini App (browser / system viewer),
    because Telegram's in-app browser blocks downloads."""
    f = await session.get(StoredFile, file_id)
    if f is None:
        raise DomainError("error.not_found", 404)
    await _check_file_access(session, actor, f)
    return {"url": signed_file_url(f)}


public_router = APIRouter()


@public_router.get("/f/{file_id}/{name}")
async def signed_file(file_id: int, name: str, e: int, s: str, session: AsyncSession = Depends(get_session)):
    if not verify_file_signature(file_id, e, s):
        raise HTTPException(403, "error.forbidden")
    f = await session.get(StoredFile, file_id)
    if f is None:
        raise DomainError("error.not_found", 404)
    try:
        data = await read_bytes(session, f)
    except FileNotFoundError:
        raise DomainError("error.not_found", 404)
    return _file_response(f, data, "private, no-store")
