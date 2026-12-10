"""What the agent says back. Fixed templates only: no customer text or order note is ever echoed into a reply."""
from __future__ import annotations


def money(amount: float, currency: str = "INR") -> str:
    symbol = "₹" if currency == "INR" else f"{currency} "
    return f"{symbol}{amount:,.2f}".replace(".00", "")


HANDOFF = ("I've passed this to a member of our support team (ticket {ticket}). A person will follow up with you "
           "shortly.")


def handoff(ticket: str, why: str = "") -> str:
    return (why + " " if why else "") + HANDOFF.format(ticket=ticket)


def ask_order_id(want: str) -> str:
    action = "check on your order" if want == "track" else "help with your refund"
    return f"I'd be happy to {action}. Could you share the order id? It looks like BL-12345."


def ask_what_they_need() -> str:
    return ("Hi! I can tell you where an order is or help with a refund. What can I do for you? Please include "
            "your order id (like BL-12345).")


def small_talk() -> str:
    return "You're welcome! Is there anything else I can help you with? Please include your order id if so."


def tracking(t: dict) -> str:
    oid, status = t["order_id"], t.get("status")
    courier, eta, delivered = t.get("courier"), t.get("eta"), t.get("delivered_date")
    if status == "delivered":
        return f"Your order {oid} was delivered on {delivered}" + (f" by {courier}." if courier else ".")
    if status == "out_for_delivery":
        return f"Good news: your order {oid} is out for delivery today with {courier}."
    if status == "shipped":
        return f"Your order {oid} has shipped with {courier}" + (f" and is expected by {eta}." if eta else ".")
    if status == "placed":
        return f"Your order {oid} has been placed and will ship soon" + (f"; it is expected by {eta}." if eta else ".")
    if status == "cancelled":
        return f"Your order {oid} was cancelled, so it will not be delivered."
    return f"Your order {oid} is currently: {status}."


def refunded(order_id: str, amount: float, refund_id: str, currency: str) -> str:
    return (f"Your refund of {money(amount, currency)} for order {order_id} has been approved and processed "
            f"(reference {refund_id}). It usually reaches your account in 5-7 working days.")


def refund_rejected(order_id: str, amount: float, currency: str) -> str:
    return (f"I'm sorry, the refund of {money(amount, currency)} for order {order_id} was not approved by our team, "
            "so no money has been moved. If you'd like, reply and I can connect you with a person.")


REFUND_TIME = "5-7 working days"


def policy_answer(policy: dict) -> str:
    return (f"You can ask for a refund on a delivered order within {policy['refund_days']} days of delivery. "
            "Large or unusual refunds are reviewed by our team. Once a refund is approved, it usually reaches your "
            f"account in {REFUND_TIME}. To track an order or ask for a refund, just send me the order id "
            "(like BL-12345).")


NOT_FOUND ="I couldn't find an order with the id {oid}."
NOT_YOURS = "I can't share details of or make changes to that order from your account."
