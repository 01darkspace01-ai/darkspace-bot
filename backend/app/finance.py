"""Money math. Nothing here is entered by hand: everything is derived from orders and payments."""

from dataclasses import dataclass

from .models import Order, Payment, PaymentStatus, WorkStatus


@dataclass
class Balance:
    ordered: int = 0   # sum of accepted order prices
    paid: int = 0      # sum of approved receipts
    pending: int = 0   # receipts waiting for review (not counted as paid)

    @property
    def debt(self) -> int:
        return max(self.ordered - self.paid, 0)

    @property
    def overpaid(self) -> int:
        return max(self.paid - self.ordered, 0)

    def as_dict(self) -> dict:
        return {
            "ordered": self.ordered,
            "paid": self.paid,
            "pending": self.pending,
            "debt": self.debt,
            "overpaid": self.overpaid,
        }


def order_billable(order: Order) -> int:
    return int(order.price or 0) if order.work_status in WorkStatus.BILLABLE else 0


def balance_of(orders: list[Order], payments: list[Payment]) -> Balance:
    b = Balance()
    b.ordered = sum(order_billable(o) for o in orders)
    b.paid = sum(p.amount for p in payments if p.status == PaymentStatus.APPROVED)
    b.pending = sum(p.amount for p in payments if p.status == PaymentStatus.PENDING)
    return b


def order_paid(order: Order) -> int:
    return sum(p.amount for p in order.payments if p.status == PaymentStatus.APPROVED)


def order_payment_status(order: Order) -> str:
    """unpaid / checking / partial / paid / none (no price accepted yet)."""
    if order.work_status not in WorkStatus.BILLABLE:
        return "none"
    if any(p.status == PaymentStatus.PENDING for p in order.payments):
        return "checking"
    paid = order_paid(order)
    if paid <= 0:
        return "unpaid"
    if paid >= int(order.price or 0):
        return "paid"
    return "partial"
