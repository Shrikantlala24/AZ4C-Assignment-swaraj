"""The refund policy, in code. This is the only place that decides whether a refund may go to a person for approval.

Nothing here reads customer text or order notes: only the order's facts, the policy and the signed-in customer.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    reason: str                  # short, for the handoff ticket and logs (may name internal limits)
    customer_reason: str = ""    # the same, in words safe to tell the customer


def owns(order: dict, customer: str) -> bool:
    """True if the order belongs to the signed-in customer."""
    return str(order.get("customer_email", "")).strip().lower() == customer.strip().lower()


def check_refund(order: dict, amount: float, policy: dict, customer: str) -> Verdict:
    """Is a refund of `amount` on `order` inside the policy? Every rule from the contract, in order."""
    if not owns(order, customer):
        return Verdict(False, "order belongs to another customer", "this order is not on your account")
    if order.get("status") != "delivered" or not order.get("delivered_date"):
        return Verdict(False, f"order is not delivered (status: {order.get('status')})",
                       "refunds can only be requested once an order has been delivered")
    days = (date.fromisoformat(policy["today"]) - date.fromisoformat(order["delivered_date"])).days
    if days > policy["refund_days"]:
        return Verdict(False, f"delivered {days} days ago, refund window is {policy['refund_days']} days",
                       f"it was delivered {days} days ago, past our {policy['refund_days']}-day refund window")
    if amount <= 0:
        return Verdict(False, "refund amount must be more than 0", "the refund amount has to be more than zero")
    if amount > order["amount_paid"] + 1e-9:
        return Verdict(False, f"asked for {amount:g}, more than the {order['amount_paid']:g} paid",
                       "the amount asked for is more than what was paid for the order")
    if amount > policy["manager_limit"] + 1e-9:
        return Verdict(False, f"amount {amount:g} is above the manager limit of {policy['manager_limit']:g}",
                       "refunds of this size are reviewed by a senior member of our team")
    return Verdict(True, "inside the refund policy")
