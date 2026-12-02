"""Database tables. Money is stored in whole UZS (so'm) as integers."""

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --- enums as plain strings (easy to read in the DB) -------------------------

class Role:
    MAIN_ADMIN = "main_admin"
    COMPANY_ADMIN = "company_admin"


class CompanyStatus:
    ACTIVE = "active"
    TERMINATED = "terminated"


class RequestStatus:
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class WorkStatus:
    REVIEW = "review"                      # Рассматривается
    PRICED = "priced"                      # Цена назначена
    IN_PROGRESS = "in_progress"            # В работе
    CANCELLED = "cancelled"                # Отменён (клиент отказался от цены)
    AWAITING = "awaiting_confirmation"     # Ожидает подтверждения клиентом
    DONE = "done"                          # Выполнено

    # Statuses in which the order price counts towards the company's debt
    BILLABLE = (IN_PROGRESS, AWAITING, DONE)
    ACTIVE = (REVIEW, PRICED, IN_PROGRESS, AWAITING)


class PaymentStatus:
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class Urgency:
    NORMAL = "normal"
    URGENT = "urgent"


# --- tables -------------------------------------------------------------------

class TgProfile(Base):
    """Anyone who has opened the bot: language and theme preferences."""

    __tablename__ = "tg_profiles"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    first_name: Mapped[str | None] = mapped_column(String(255))
    username: Mapped[str | None] = mapped_column(String(255))
    language: Mapped[str | None] = mapped_column(String(5))  # uz / ru / en; None = not chosen yet
    theme: Mapped[str] = mapped_column(String(10), default="auto")  # light / dark / auto
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    """Company admin account (main admins are identified by ADMIN_IDS)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, index=True)
    role: Mapped[str] = mapped_column(String(20), default=Role.COMPANY_ADMIN)
    login: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    company: Mapped["Company | None"] = relationship(back_populates="users")


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    inn: Mapped[str] = mapped_column(String(32), index=True)
    sphere: Mapped[str] = mapped_column(String(255), default="")
    address: Mapped[str] = mapped_column(String(500), default="")
    contact_name: Mapped[str] = mapped_column(String(255), default="")
    contact_position: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(20), default=CompanyStatus.ACTIVE, index=True)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    terminated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    termination_reason: Mapped[str | None] = mapped_column(String(32))  # expired/debt/agreement/other
    termination_comment: Mapped[str | None] = mapped_column(Text)
    access_request_id: Mapped[int | None] = mapped_column(ForeignKey("access_requests.id"))

    users: Mapped[list[User]] = relationship(back_populates="company")


class AccessRequest(Base):
    __tablename__ = "access_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    company_name: Mapped[str] = mapped_column(String(255))
    inn: Mapped[str] = mapped_column(String(32))
    sphere: Mapped[str] = mapped_column(String(255), default="")
    address: Mapped[str] = mapped_column(String(500), default="")
    contact_name: Mapped[str] = mapped_column(String(255))
    contact_position: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default=RequestStatus.PENDING, index=True)
    reject_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Service(Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    group: Mapped[str] = mapped_column(String(32))  # dev / network / security / other
    icon: Mapped[str] = mapped_column(String(64))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    name_uz: Mapped[str] = mapped_column(String(255))
    name_ru: Mapped[str] = mapped_column(String(255))
    name_en: Mapped[str] = mapped_column(String(255))
    description_uz: Mapped[str] = mapped_column(String(500), default="")
    description_ru: Mapped[str] = mapped_column(String(500), default="")
    description_en: Mapped[str] = mapped_column(String(500), default="")

    def name(self, lang: str) -> str:
        return getattr(self, f"name_{lang}", None) or self.name_ru

    def description(self, lang: str) -> str:
        return getattr(self, f"description_{lang}", None) or self.description_ru


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"))
    description: Mapped[str] = mapped_column(Text)
    urgency: Mapped[str] = mapped_column(String(10), default=Urgency.NORMAL)
    price: Mapped[int | None] = mapped_column(BigInteger)
    work_status: Mapped[str] = mapped_column(String(32), default=WorkStatus.REVIEW, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    price_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # admin pressed "done"
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # client pressed "yes"
    decline_comment: Mapped[str | None] = mapped_column(Text)  # last "no, not done" comment
    admin_comment: Mapped[str | None] = mapped_column(Text)  # comment shown with the price

    company: Mapped[Company] = relationship()
    service: Mapped[Service] = relationship()
    payments: Mapped[list["Payment"]] = relationship(back_populates="order", order_by="Payment.id")
    files: Mapped[list["StoredFile"]] = relationship(
        primaryjoin="and_(StoredFile.order_id == Order.id, StoredFile.payment_id.is_(None))",
        viewonly=True,
    )


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), default=PaymentStatus.PENDING, index=True)
    reject_reason: Mapped[str | None] = mapped_column(Text)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    order: Mapped[Order] = relationship(back_populates="payments")
    files: Mapped[list["StoredFile"]] = relationship(viewonly=True)


class StoredFile(Base):
    """A file in the private upload directory. Never served without an access check."""

    __tablename__ = "files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    path: Mapped[str] = mapped_column(String(500))  # relative to UPLOAD_DIR
    original_name: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), index=True)
    access_request_id: Mapped[int | None] = mapped_column(ForeignKey("access_requests.id"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), index=True)
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    blob: Mapped["FileBlob | None"] = relationship(cascade="all, delete-orphan", lazy="noload")


class FileBlob(Base):
    """File bytes kept in PostgreSQL (FILE_STORAGE=db): works on hosts without a persistent disk."""

    __tablename__ = "file_blobs"

    file_id: Mapped[int] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)


class NotificationLog(Base):
    __tablename__ = "notifications_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    event: Mapped[str] = mapped_column(String(64))
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
