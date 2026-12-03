"""Models -> JSON-ready dicts for the Mini App."""

from datetime import datetime

from .finance import Balance, order_paid, order_payment_status
from .models import AccessRequest, Company, Order, Payment, Service, StoredFile
from .queries import aware
from .serialize_items import item_out


def iso(dt: datetime | None) -> str | None:
    dt = aware(dt)
    return dt.isoformat() if dt else None


def service_out(s: Service) -> dict:
    return {
        "id": s.id,
        "code": s.code,
        "group": s.group,
        "icon": s.icon,
        "name": {"uz": s.name_uz, "ru": s.name_ru, "en": s.name_en},
        "description": {"uz": s.description_uz, "ru": s.description_ru, "en": s.description_en},
    }


def file_out(f: StoredFile) -> dict:
    return {"id": f.id, "name": f.original_name, "mime": f.mime, "size": f.size}


def payment_out(p: Payment) -> dict:
    return {
        "id": p.id,
        "order_id": p.order_id,
        "company_id": p.company_id,
        "amount": p.amount,
        "status": p.status,
        "reject_reason": p.reject_reason,
        "uploaded_at": iso(p.uploaded_at),
        "reviewed_at": iso(p.reviewed_at),
        "files": [file_out(f) for f in p.files],
    }


def product_out(p) -> dict:
    return {
        "id": p.id,
        "icon": p.icon,
        "name": {"uz": p.name_uz or p.name_ru, "ru": p.name_ru, "en": p.name_en or p.name_ru},
        "description": {"uz": p.description_uz or p.description_ru, "ru": p.description_ru,
                        "en": p.description_en or p.description_ru},
        "raw": {"name_ru": p.name_ru, "name_uz": p.name_uz, "name_en": p.name_en,
                "description_ru": p.description_ru, "description_uz": p.description_uz,
                "description_en": p.description_en},
        "price": p.price,
        "stock": p.stock,
        "is_active": p.is_active,
        "photo_id": p.photo_file_id,
    }


def order_out(o: Order, full: bool = False) -> dict:
    data = {
        "id": o.id,
        "kind": o.kind,
        "items": [item_out(i) for i in o.items],
        "client_offer": o.client_offer,
        "company_id": o.company_id,
        "company": o.company.name if o.company else None,
        "service_id": o.service_id,
        "urgency": o.urgency,
        "price": o.price,
        "work_status": o.work_status,
        "payment_status": order_payment_status(o),
        "paid": order_paid(o),
        "created_at": iso(o.created_at),
        "has_return": bool(o.decline_comment) and o.work_status == "in_progress",
    }
    if full:
        data.update({
            "description": o.description,
            "admin_comment": o.admin_comment,
            "decline_comment": o.decline_comment,
            "price_set_at": iso(o.price_set_at),
            "accepted_at": iso(o.accepted_at),
            "cancelled_at": iso(o.cancelled_at),
            "completed_at": iso(o.completed_at),
            "confirmed_at": iso(o.confirmed_at),
            "files": [file_out(f) for f in o.files],
            "payments": [payment_out(p) for p in o.payments],
            "offers": [{"by": x.by, "amount": x.amount, "comment": x.comment, "result": x.result,
                        "at": iso(x.created_at)} for x in o.offers],
            "agreed_by": o.agreed_by,
            "cancelled_by": o.cancelled_by,
            "cancel_reason": o.cancel_reason,
        })
    return data


def company_out(c: Company, balance: Balance | None = None, attention: int = 0) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "inn": c.inn,
        "sphere": c.sphere,
        "address": c.address,
        "contact_name": c.contact_name,
        "contact_position": c.contact_position,
        "phone": c.phone,
        "status": c.status,
        "connected_at": iso(c.connected_at),
        "terminated_at": iso(c.terminated_at),
        "termination_reason": c.termination_reason,
        "termination_comment": c.termination_comment,
        "balance": (balance or Balance()).as_dict(),
        "attention": attention,
    }


def request_out(r: AccessRequest, files: list[StoredFile] | None = None) -> dict:
    return {
        "id": r.id,
        "telegram_id": r.telegram_id,
        "company_name": r.company_name,
        "inn": r.inn,
        "sphere": r.sphere,
        "address": r.address,
        "contact_name": r.contact_name,
        "contact_position": r.contact_position,
        "phone": r.phone,
        "status": r.status,
        "reject_reason": r.reject_reason,
        "created_at": iso(r.created_at),
        "reviewed_at": iso(r.reviewed_at),
        "files": [file_out(f) for f in (files or [])],
    }
