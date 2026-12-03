"""Read-side: balances, lists, dashboard and calendar. Data volume is small (B2B), so
aggregation is done in Python over a handful of rows to keep it portable and simple."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .config import get_settings
from .finance import Balance, balance_of, order_billable
from .serialize_items import item_out
from .models import (
    AccessRequest,
    Company,
    CompanyStatus,
    Order,
    Payment,
    PaymentStatus,
    RequestStatus,
    WorkStatus,
)


def aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def local(dt: datetime | None) -> datetime | None:
    dt = aware(dt)
    return dt.astimezone(get_settings().tz) if dt else None


def month_bounds(year: int, month: int) -> tuple[datetime, datetime]:
    tz = get_settings().tz
    start = datetime(year, month, 1, tzinfo=tz)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=tz)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def in_range(dt: datetime | None, start: datetime, end: datetime) -> bool:
    dt = aware(dt)
    return dt is not None and start <= dt < end


async def company_balance(session: AsyncSession, company_id: int) -> Balance:
    orders = (await session.scalars(select(Order).where(Order.company_id == company_id))).all()
    payments = (await session.scalars(select(Payment).where(Payment.company_id == company_id))).all()
    return balance_of(list(orders), list(payments))


async def all_balances(session: AsyncSession) -> dict[int, Balance]:
    orders = (await session.scalars(select(Order))).all()
    payments = (await session.scalars(select(Payment))).all()
    result: dict[int, Balance] = {}
    for o in orders:
        result.setdefault(o.company_id, Balance()).ordered += order_billable(o)
    for p in payments:
        b = result.setdefault(p.company_id, Balance())
        if p.status == PaymentStatus.APPROVED:
            b.paid += p.amount
        elif p.status == PaymentStatus.PENDING:
            b.pending += p.amount
    return result


async def attention_counts(session: AsyncSession) -> dict[int, int]:
    """Per company: orders waiting for a price + receipts waiting for review + 'not done' returns."""
    counts: dict[int, int] = {}
    waiting = select(Order.company_id).where(Order.work_status.in_((WorkStatus.REVIEW, WorkStatus.NEGOTIATION)))
    for cid in (await session.scalars(waiting)).all():
        counts[cid] = counts.get(cid, 0) + 1
    for cid in (await session.scalars(select(Payment.company_id).where(Payment.status == PaymentStatus.PENDING))).all():
        counts[cid] = counts.get(cid, 0) + 1
    returned = select(Order.company_id).where(
        Order.work_status == WorkStatus.IN_PROGRESS, Order.decline_comment.is_not(None)
    )
    for cid in (await session.scalars(returned)).all():
        counts[cid] = counts.get(cid, 0) + 1
    return counts


async def list_companies(session: AsyncSession) -> list[tuple[Company, Balance, int]]:
    companies = (await session.scalars(select(Company).order_by(Company.name))).all()
    balances = await all_balances(session)
    attention = await attention_counts(session)
    return [(c, balances.get(c.id, Balance()), attention.get(c.id, 0)) for c in companies]


async def dashboard(session: AsyncSession, year: int) -> dict:
    now_local = datetime.now(get_settings().tz)
    companies = (await session.scalars(select(Company))).all()
    names = {c.id: c.name for c in companies}
    balances = await all_balances(session)

    approved = (await session.scalars(select(Payment).where(Payment.status == PaymentStatus.APPROVED))).all()
    m_start, m_end = month_bounds(now_local.year, now_local.month)
    received_month = sum(p.amount for p in approved if in_range(p.reviewed_at, m_start, m_end))

    monthly = []
    for m in range(1, 13):
        s, e = month_bounds(year, m)
        monthly.append(sum(p.amount for p in approved if in_range(p.reviewed_at, s, e)))

    review_orders = (await session.scalars(
        select(Order).where(Order.work_status.in_((WorkStatus.REVIEW, WorkStatus.NEGOTIATION)))
        .options(selectinload(Order.service), selectinload(Order.company), selectinload(Order.items))
        .order_by(Order.created_at.desc())
    )).all()
    returned_orders = (await session.scalars(
        select(Order).where(Order.work_status == WorkStatus.IN_PROGRESS, Order.decline_comment.is_not(None))
        .options(selectinload(Order.service), selectinload(Order.company), selectinload(Order.items))
    )).all()
    pending_payments = (await session.scalars(
        select(Payment).where(Payment.status == PaymentStatus.PENDING)
        .options(selectinload(Payment.order).selectinload(Order.items)).order_by(Payment.uploaded_at.desc())
    )).all()
    pending_requests = (await session.scalars(
        select(AccessRequest).where(AccessRequest.status == RequestStatus.PENDING).order_by(AccessRequest.created_at.desc())
    )).all()

    attention = []
    for r in pending_requests:
        attention.append({"type": "access_request", "id": r.id, "company": r.company_name, "at": aware(r.created_at)})
    for p in pending_payments:
        attention.append({"type": "receipt", "id": p.id, "order_id": p.order_id, "company": names.get(p.company_id, ""),
                          "kind": p.order.kind, "service_id": p.order.service_id,
                          "items": [item_out(i) for i in p.order.items],
                          "amount": p.amount, "at": aware(p.uploaded_at)})
    for o in review_orders:
        kind = "negotiation" if o.work_status == WorkStatus.NEGOTIATION else (
            "shop_order" if o.kind == "product" else "new_order")
        attention.append({"type": kind, "id": o.id, "order_id": o.id, "company": o.company.name,
                          "kind": o.kind, "items": [item_out(i) for i in o.items],
                          "amount": o.client_offer if kind == "negotiation" else None,
                          "service_id": o.service_id, "urgency": o.urgency, "at": aware(o.created_at)})
    for o in returned_orders:
        attention.append({"type": "not_done", "id": o.id, "order_id": o.id, "company": o.company.name,
                          "kind": o.kind, "items": [item_out(i) for i in o.items],
                          "service_id": o.service_id, "at": aware(o.completed_at or o.accepted_at)})
    attention.sort(key=lambda x: x["at"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

    debtors = sorted(
        ({"company_id": cid, "company": names.get(cid, ""), "debt": b.debt} for cid, b in balances.items() if b.debt > 0),
        key=lambda x: x["debt"], reverse=True,
    )[:5]

    recent = (await session.scalars(
        select(Order).options(selectinload(Order.company), selectinload(Order.payments), selectinload(Order.items))
        .order_by(Order.created_at.desc()).limit(5)
    )).all()

    return {
        "active_companies": sum(1 for c in companies if c.status == CompanyStatus.ACTIVE),
        "total_debt": sum(b.debt for b in balances.values()),
        "received_month": received_month,
        "attention_count": len(attention),
        "attention": attention[:20],
        "top_debtors": debtors,
        "monthly_income": monthly,
        "year": year,
        "recent_orders": recent,
    }


async def calendar(session: AsyncSession, year: int, month: int, company_id: int | None) -> dict:
    start, end = month_bounds(year, month)
    q_orders = select(Order).options(selectinload(Order.company), selectinload(Order.items)).where(Order.created_at >= start, Order.created_at < end)
    q_pay = (select(Payment).options(selectinload(Payment.order).selectinload(Order.company),
                                     selectinload(Payment.order).selectinload(Order.items))
             .where(Payment.status == PaymentStatus.APPROVED, Payment.reviewed_at >= start, Payment.reviewed_at < end))
    if company_id:
        q_orders = q_orders.where(Order.company_id == company_id)
        q_pay = q_pay.where(Payment.company_id == company_id)
    orders = (await session.scalars(q_orders)).all()
    payments = (await session.scalars(q_pay)).all()

    events = []
    for o in orders:
        events.append({"type": "order", "at": local(o.created_at), "order_id": o.id, "service_id": o.service_id,
                       "kind": o.kind, "items": [item_out(i) for i in o.items],
                       "company_id": o.company_id, "company": o.company.name, "price": o.price,
                       "work_status": o.work_status})
    for p in payments:
        events.append({"type": "payment", "at": local(p.reviewed_at), "payment_id": p.id, "order_id": p.order_id,
                       "kind": p.order.kind, "items": [item_out(i) for i in p.order.items],
                       "service_id": p.order.service_id, "company_id": p.company_id, "company": p.order.company.name,
                       "amount": p.amount})
    events.sort(key=lambda e: e["at"])
    ordered = sum(order_billable(o) for o in orders)
    paid = sum(p.amount for p in payments)
    return {
        "year": year,
        "month": month,
        "events": events,
        "totals": {"ordered": ordered, "paid": paid, "debt": max(ordered - paid, 0)},
    }


def default_period() -> tuple[int, int]:
    now = datetime.now(get_settings().tz)
    return now.year, now.month

