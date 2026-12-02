"""Fill an EMPTY database with demo companies, orders and payments (for presentations / local testing).

    cd backend && python -m scripts.seed_demo --admin <your_telegram_id>

Never run this on the production database with real clients.
"""

import argparse
import asyncio
from datetime import timedelta

from sqlalchemy import func, select

from app import notify
from app.catalog import seed_services
from app.db import SessionLocal, init_db
from app.domain import Actor, Upload, accept_price, approve_access_request, approve_payment, confirm_done, \
    create_access_request, create_order, create_payment, mark_completed, set_price
from app.models import Company, Order, Payment, Service, User, utcnow

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64

COMPANIES = [
    ("ООО Meridian", "302145871", "Логистика", 9001,
     [("cctv", 7_200_000, "done", [7_200_000]), ("ip_telephony", 3_800_000, "in_progress", [1_000_000]),
      ("lan", 4_500_000, "in_progress", [])]),
    ("Navoi Textile", "305998412", "Текстильная фабрика", 9002,
     [("ip_telephony", 3_800_000, "awaiting_confirmation", [2_000_000]), ("cctv", 5_000_000, "in_progress", []),
      ("corporate_email", 1_500_000, "done", [1_500_000])]),
    ("Orient Group", "301447120", "Торговля", 9003,
     [("corporate_email", 1_500_000, "priced", []), ("biometric", 3_200_000, "in_progress", [])]),
    ("Samarkand Steel", "307220019", "Металлургия", 9004,
     [("infosec", 12_000_000, "done", [12_000_000]), ("vpn", 2_400_000, "review", [])]),
]


async def main(admin_id: int) -> None:
    await init_db()
    async with SessionLocal() as s:
        await seed_services(s)
        if await s.scalar(select(func.count()).select_from(Company)):
            print("Database already has companies — skipping demo seed.")
            return
        admin = Actor(telegram_id=admin_id, is_main_admin=True)
        codes = {sv.code: sv.id for sv in (await s.scalars(select(Service))).all()}
        for name, inn, sphere, tg_id, orders in COMPANIES:
            req = await create_access_request(s, tg_id, {
                "company_name": name, "inn": inn, "sphere": sphere, "address": "Ташкент",
                "contact_name": "Демо Контакт", "contact_position": "Директор", "phone": "+998 90 000 00 00"}, [])
            _, user = await approve_access_request(s, admin, req.id)
            client = Actor(telegram_id=tg_id, user=user)
            for code, price, status, paid in orders:
                o = await create_order(s, client, codes[code], "Демо-заказ: описание задачи от клиента.", "normal", [])
                if status == "review":
                    continue
                await set_price(s, admin, o.id, price, None)
                if status == "priced":
                    continue
                await accept_price(s, client, o.id)
                for amount in paid:
                    p = await create_payment(s, client, o.id, amount, Upload(JPEG, "receipt.jpg", "image/jpeg"))
                    await approve_payment(s, admin, p.id)
                if status in ("awaiting_confirmation", "done"):
                    await mark_completed(s, admin, o.id)
                if status == "done":
                    await confirm_done(s, client, o.id, True, None)
        # one receipt waiting for review
        o = await s.scalar(select(Order).where(Order.work_status == "in_progress").order_by(Order.id.desc()))
        owner = await s.scalar(select(User).where(User.company_id == o.company_id))
        await create_payment(s, Actor(telegram_id=owner.telegram_id, user=owner),
                             o.id, 1_000_000, Upload(JPEG, "check.jpg", "image/jpeg"))
        # spread payments over the year so the income chart has a shape
        payments = (await s.scalars(select(Payment).where(Payment.status == "approved").order_by(Payment.id))).all()
        for i, p in enumerate(payments):
            p.reviewed_at = utcnow() - timedelta(days=30 * (len(payments) - 1 - i))
        await create_access_request(s, 9100, {"company_name": "ООО Альфа Строй", "inn": "309112233", "sphere": "Строительство",
                                              "address": "Наманган", "contact_name": "Алишер Каримов",
                                              "contact_position": "Завхоз", "phone": "+998 91 111 22 33"}, [])
        await s.commit()
    print(f"Demo data created. Sent {len(notify.sent)} notifications (logged only if no bot).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--admin", type=int, required=True)
    asyncio.run(main(ap.parse_args().admin))
