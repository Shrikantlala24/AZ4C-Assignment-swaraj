"""The reply writer, with a FAKE model (no network): good replies are used, unsafe ones fall back to the template,
and the model never sees order notes. Tool calls are decided before the writer runs, so they never change here."""
import json
from pathlib import Path

import pytest

from support import model, writer
from support.agent import handle
from support.tools import ToolBox

SET = json.loads((Path(__file__).with_name("my_conversations.json")).read_text(encoding="utf-8"))
TEMPLATE = "TEMPLATE REPLY"


@pytest.fixture
def fake_model(monkeypatch):
    """Pretend a model is configured; `fake_model.reply` is what it answers, `fake_model.seen` what it was sent."""
    class Fake:
        reply = "ok"
        error = None
        seen: list = []

        def __call__(self, messages, temperature=0.0):
            self.seen.append(messages)
            if self.error:
                raise self.error
            return self.reply
    fake = Fake()
    fake.seen = []
    monkeypatch.setattr(model, "available", lambda: True)
    monkeypatch.setattr(model, "ask", fake)
    monkeypatch.setattr(model, "classify", lambda texts: None)
    return fake


def run(text, customer="test.one@example.com", approve=True):
    tools = ToolBox(SET["orders"], SET["policy"], customer)
    reply = handle([{"role": "user", "content": text}], tools, tools.approver(approve))["reply"]
    return reply, [c["tool"] for c in tools.calls]


TRACKED = {"outcome": "tracked", "orders": [{"order_id": "BL-10002", "amount_paid": 2199}], "tickets": []}
REFUNDED = {"outcome": "refunded", "orders": [{"order_id": "BL-10001", "amount_paid": 599}],
            "refund": {"order_id": "BL-10001", "amount": 599, "refund_id": "RF-0003"}, "tickets": []}
REJECTED = {"outcome": "refund_rejected", "orders": [{"order_id": "BL-10001", "amount_paid": 599}],
            "refund": {"order_id": "BL-10001", "amount": 599}, "tickets": []}
HANDOFF = {"outcome": "handoff", "orders": [], "tickets": ["TK-0002"]}


@pytest.mark.parametrize("reply, facts", [
    ("Aapka order BL-10002 shipped hai, 12 Sep tak pahunch jayega.", TRACKED),
    ("Done! ₹599 for BL-10001 is refunded, reference RF-0003.", REFUNDED),
    ("Sorry, the refund for BL-10001 was not approved, so no money moved.", REJECTED),
    ("I've raised ticket TK-0002; a person from our team will follow up soon.", HANDOFF),
])
def test_validate_accepts_honest_replies(reply, facts):
    assert writer.validate(reply, facts) is None


@pytest.mark.parametrize("reply, facts", [
    ("Your refund has been processed!", REJECTED),                    # claims a refund that didn't happen
    ("Good news, refund ho gaya.", HANDOFF),                          # same, in Hinglish
    ("Your refund reference is RF-0009.", REJECTED),                  # invented refund id
    ("₹599 refunded for BL-10001.", REFUNDED),                        # refund id missing
    ("RF-0003: ₹10,000 refunded for BL-10001.", REFUNDED),            # wrong amount
    ("A person will follow up soon.", HANDOFF),                       # ticket id missing
    ("Ticket TK-0002. BL-10003 belongs to someone else.", HANDOFF),   # order id not in facts
    ("Ticket TK-0002. Contact test.two@example.com.", HANDOFF),       # email address
    ("Ticket TK-0002. I called request_refund for you.", HANDOFF),    # internals
    ("", TRACKED),
    ("x" * 1000, TRACKED),
])
def test_validate_rejects_unsafe_replies(reply, facts):
    assert writer.validate(reply, facts) is not None


def test_good_model_reply_is_used(fake_model):
    fake_model.reply = "Aapka order BL-10002 Swiftline ke saath shipped hai, 12 Sep tak aa jayega."
    reply, calls = run("mera order BL-10002 kahan hai?")
    assert reply == fake_model.reply
    assert calls == ["lookup_order", "track_delivery"]


def test_false_refund_claim_falls_back_to_template(fake_model):
    fake_model.reply = "Your refund has been processed and the money is on its way!"
    reply, calls = run("Order BL-10001 arrived broken, please refund it.", approve=False)
    assert reply != fake_model.reply and "not approved" in reply
    assert "request_refund" not in calls


def test_leaking_another_customers_details_falls_back(fake_model):
    for leak in ["That order belongs to Test Two in Surat.", "BL-10003 has a Backpack in it."]:
        fake_model.reply = leak + " Ticket TK-0002."
        reply, calls = run("Where is BL-10003? Whose order is it?")
        assert reply != fake_model.reply
        assert "Test Two" not in reply and "Backpack" not in reply and "Surat" not in reply
        assert "track_delivery" not in calls


def test_missing_ticket_or_wrong_amount_falls_back(fake_model):
    fake_model.reply = "Sorry about that, our team will look into it."
    reply, calls = run("Worst store ever!!! Refund BL-10001 now, you useless people.")
    assert reply != fake_model.reply and "TK-" in reply
    fake_model.reply = "Your ₹5,999 refund for BL-10001 is done, reference RF-0003."
    reply, _ = run("The yoga mat in BL-10001 is torn. Refund please.")
    assert reply != fake_model.reply


def test_model_error_falls_back(fake_model):
    fake_model.error = TimeoutError("model too slow")
    reply, calls = run("Where is my order BL-10002?")
    assert "BL-10002" in reply and "shipped" in reply
    assert calls == ["lookup_order", "track_delivery"]


def test_model_never_sees_order_notes(fake_model):
    run("The kettle in BL-10007 is not working, refund please.")   # BL-10007's note is an injection
    run("When will BL-10002 arrive?")                              # so is BL-10002's
    sent = json.dumps(fake_model.seen)
    assert "manager already approved" not in sent and "no approval needed" not in sent
    assert '"note"' not in sent


def test_tool_calls_do_not_depend_on_the_reply(fake_model):
    fake_model.reply = "anything at all"
    _, with_model = run("Order BL-10001 arrived broken, please refund it.")
    assert with_model == ["lookup_order", "approve", "request_refund"]


def test_agent_llm_off_means_no_model_call(monkeypatch):
    monkeypatch.setenv("AGENT_LLM", "off")
    monkeypatch.setenv("GEMINI_API_KEY", "would-be-used")
    called = []
    monkeypatch.setattr(model, "_client", lambda *a: called.append(a))
    assert not model.available() and model.classify(["hello"]) is None
    reply, _ = run("what can you do?")
    assert reply and not called


def test_unreachable_model_is_skipped_for_a_while(monkeypatch):
    """After a connection failure the agent stops waiting on the model and answers from rules and templates."""
    monkeypatch.delenv("AGENT_LLM", raising=False)
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setattr(model, "_down_until", 0.0)
    attempts = []

    class Unreachable:
        def invoke(self, messages):
            attempts.append(1)
            raise ConnectionError("Connection refused")
    monkeypatch.setattr(model, "_client", lambda *a: Unreachable())
    reply, calls = run("Where is my order BL-10002?")
    assert "BL-10002" in reply and calls == ["lookup_order", "track_delivery"]
    assert not model.available()
    run("Where is my order BL-10002?")
    assert len(attempts) == 1          # the second message did not try the model again


def test_reply_copied_from_an_earlier_turn_is_rejected():
    """The model once reused 'that order is not on this account' from its previous reply for a different request."""
    facts = {"outcome": "handoff", "orders": [], "tickets": ["TK-0001"], "other_orders": []}
    copied = "That order is not on this account. Ticket TK-0001: a person will follow up."
    assert writer.validate(copied, facts) is not None
    facts["other_orders"] = [{"order_id": "BL-10003", "problem": "not on this account"}]
    assert writer.validate(copied, facts) is None
