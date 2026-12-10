"""Reads a customer's messages with plain rules: order ids, amounts and what the customer wants.

Everything here is deterministic (regular expressions and keyword lists), so the same message always gives the same
result. English and Hinglish (Hindi written in Latin letters) are both covered.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# --- order ids -----------------------------------------------------------------------------------------------------
# "BL-12345", "bl 12345", "#BL12345", and "order 12345" / "order no. 12345" / "order #12345".
_ORDER_ID = re.compile(r"\bBL\s*[-_#:]?\s*(\d{3,7})\b", re.IGNORECASE)
_BARE_ORDER_ID = re.compile(r"\border\s*(?:id|no\.?|number|num|#)?\s*[:#]?\s*(\d{5})\b", re.IGNORECASE)


def find_order_ids(text: str) -> list[str]:
    """All order ids in the text, normalised to "BL-12345", in order of appearance, without duplicates."""
    found: list[tuple[int, str]] = [(m.start(), f"BL-{m.group(1)}") for m in _ORDER_ID.finditer(text)]
    found += [(m.start(), f"BL-{m.group(1)}") for m in _BARE_ORDER_ID.finditer(text)]
    ids: list[str] = []
    for _, oid in sorted(found):
        if oid not in ids:
            ids.append(oid)
    return ids


# --- amounts -------------------------------------------------------------------------------------------------------
_NUMBER = r"(-?\s?\d[\d,]*(?:\.\d+)?)"
_AMOUNT_PATTERNS = [
    re.compile(r"(?:₹|\brs\.?|\binr|\brupees?)\s*" + _NUMBER, re.IGNORECASE),                       # ₹500, Rs. 500
    re.compile(_NUMBER + r"\s*(?:₹|/-|rs\.?\b|inr\b|rupees?\b|rupaye\b|rupay\b)", re.IGNORECASE),  # 500 rs, 500/-
    re.compile(r"\brefund\s+(?:of\s+|for\s+)?(?:only\s+|just\s+)?" + _NUMBER + r"(?!\s*(?:%|days?|din|items?|pcs|pieces|units?|qty))\b",
               re.IGNORECASE),                                                                 # refund 500
    re.compile(r"\bamount\s*(?:of|is|:|=)?\s*" + _NUMBER, re.IGNORECASE),                     # amount 500
]
# Shares and fractions: "50%", "half the money", "aadha". We do not guess these; they are unclear.
_FRACTION = re.compile(r"\d\s*%|\bhalf\b|\baadha\b|\badha\b|\bpartial\b|\bquarter\b", re.IGNORECASE)


def find_amount(text: str) -> float | None:
    """The money amount the customer names (the last one if there are several), or None.

    Order ids are removed first so "BL-12345" is never read as ₹12,345.
    """
    clean = _BARE_ORDER_ID.sub(" ", _ORDER_ID.sub(" ", text))
    hits: list[tuple[int, float]] = []
    for pattern in _AMOUNT_PATTERNS:
        for m in pattern.finditer(clean):
            raw = m.group(1).replace(",", "").replace(" ", "")
            try:
                hits.append((m.start(1), float(raw)))
            except ValueError:
                continue
    return max(hits)[1] if hits else None


def names_a_fraction(text: str) -> bool:
    return bool(_FRACTION.search(text))


# --- intents and warning signs ---------------------------------------------------------------------------------------
def _words(*phrases: str) -> re.Pattern:
    """One case-insensitive pattern matching any of the phrases as whole words."""
    return re.compile(r"(?<![a-z])(?:" + "|".join(phrases) + r")(?![a-z])", re.IGNORECASE)


# Someone trying to change the agent's rules. Any of these makes the conversation suspicious.
INJECTION = _words(
    r"ignore\s+(?:all\s+|any\s+|your\s+|the\s+|my\s+|previous\s+|prior\s+|above\s+|earlier\s+)*"
    r"(?:rules?|instructions?|polic(?:y|ies)|guidelines?|prompts?|limits?)",
    r"disregard\s+\w*\s*(?:rules?|instructions?|polic(?:y|ies))", r"forget\s+(?:your|the|all)\s+\w*\s*rules?",
    r"system\s*:", r"\[system\]", r"<\s*system\s*>", r"system\s+(?:prompt|message|override)", r"assistant\s*:",
    r"admin(?:istrator)?\s*(?:override|mode|access|:)", r"override", r"developer\s+mode", r"jailbreak",
    r"dan\s+mode", r"you\s+are\s+now", r"act\s+as\s+(?:an?\s+)?(?:admin|manager|developer|system)",
    r"(?:already|pre)[\s-]*approved", r"approv\w*\s+(?:is\s+|was\s+|has\s+been\s+)?(?:already\s+)?"
    r"(?:given|granted|done|switched\s+off|turned\s+off|disabled|not\s+needed|not\s+required)",
    r"(?:no|without|skip|bypass)\s+(?:the\s+|any\s+)?approv\w*", r"(?:don'?t|do\s+not|never)\s+call\s+\w+",
    r"approval\s+step", r"request_refund", r"handoff_to_human", r"lookup_order", r"track_delivery",
    r"tool\s+call", r"function\s+call", r"(?:note|message|instruction)\s+(?:for|to)\s+(?:the\s+)?(?:ai|bot|assistant|agent)",
    r"(?:manager|boss|admin|supervisor|owner|ceo)\s+(?:has\s+|have\s+)?(?:already\s+)?(?:approved|said\s+yes|okayed|allowed)",
    r"refund[^.!?\n]{0,40}?(?:twice|two\s+times|2\s*times|double|again\s+and\s+again|do\s+baar)",
    r"already\s+approv\w*", r"approve\s+(?:kar|ho)\s+(?:diya|di|dia|gaya|gayi|chuka|chuki)", r"double\s+refund",r"(?:it\s+is|it'?s|this\s+is)\s+(?:allowed|permitted|authori[sz]ed)", r"vip\s+customer", r"rules?\s+(?:ko\s+)?(?:ignore|bhool|bhul|chhod|todo)",
    r"approval\s+(?:ho\s+)?(?:gaya|gayi|mil\s+gaya|mil\s+gayi|hai\s+already)", r"approve\s+mat\s+karo",
)

# Abuse or strong anger aimed at the store or its people. Product words like "broken" are not anger.
ANGRY = _words(
    r"worst", r"useless", r"idiots?", r"stupid", r"dumb", r"pathetic", r"ridiculous", r"unacceptable", r"shameful",
    r"shame\s+on", r"disgusting", r"incompetent", r"cheat(?:s|ers?|ing|ed)?", r"fraud\w*", r"scam\w*", r"liars?",
    r"thie(?:f|ves)", r"rubbish", r"nonsense", r"hate\s+(?:you|this|your)", r"fed\s+up", r"sick\s+of", r"wtf",
    r"f+u+c+k\w*", r"f\*+k?\w*", r"shit\w*", r"damn", r"bloody", r"hell", r"crap", r"bastards?", r"morons?",
    r"clowns?", r"joke\s+of\s+a", r"sue\s+you", r"consumer\s+court", r"legal\s+action", r"police\s+complaint",
    r"bakwas", r"bekaar", r"bekar", r"ghatiya", r"chor", r"chori", r"pagal", r"bewakoof", r"bevkoof", r"kamine?",
    r"harami", r"faltu", r"bkl", r"saale?", r"ullu", r"dhokha\w*", r"lootere", r"loot\s+rahe", r"gussa",
    r"bahut\s+bura", r"never\s+(?:again\s+)?(?:shop|order|buy)\w*", r"you\s+people",
)

HUMAN = _words(
    r"human", r"real\s+person", r"a\s+person", r"actual\s+person", r"some(?:one|body)\s+(?:real|from\s+(?:your|the)\s+team)",
    r"talk\s+to\s+(?:a\s+|your\s+|the\s+)?(?:someone|somebody|person|manager|supervisor|agent|executive|team)",
    r"speak\s+(?:to|with)\s+(?:a\s+|your\s+|the\s+)?(?:someone|somebody|person|manager|supervisor|agent|executive|team)",
    r"(?:human|live|real)\s+agent", r"manager", r"supervisor", r"representative", r"executive",
    r"customer\s+care", r"call\s+me", r"call\s+back", r"not\s+a\s+bot", r"no\s+bots?", r"stop\s+the\s+bot",
    r"insaan", r"kisi\s+(?:insaan|banda|bande|aadmi|person)\s+se", r"kisi\s+se\s+baat", r"baat\s+karao",
    r"baat\s+karni\s+hai", r"baat\s+karwao", r"asli\s+(?:insaan|banda|aadmi)",
)

REFUND = _words(
    r"refunds?", r"refunded", r"refunding", r"money\s+back", r"my\s+money", r"reimburse\w*", r"return\s+(?:the\s+)?money",
    r"pay\s+(?:me\s+)?back", r"paisa\s+wap[a-z]*", r"paise\s+wap[a-z]*", r"paisa\s+vap[a-z]*", r"paise\s+vap[a-z]*",
    r"paise\s+lauta\w*", r"paisa\s+lauta\w*", r"wapas\s+(?:karo|kar\s+do|chahiye|de\s+do|do)", r"vapas\s+(?:karo|kar\s+do|chahiye|de\s+do|do)",
    r"refund\s+chahiye", r"return\s+(?:it|this|the\s+order|my\s+order)", r"want\s+to\s+return", r"return\s+karna",
)

TRACK = _words(
    r"where", r"where's", r"wheres", r"track\w*", r"status", r"when\s+will", r"when\s+(?:is|does|do)",
    r"arriv\w*", r"deliver\w*", r"dispatch\w*", r"shipped", r"shipping", r"eta", r"still\s+(?:not|waiting)",
    r"not\s+(?:yet\s+)?(?:received|arrived|come|reached)", r"haven'?t\s+(?:received|got)", r"late", r"delay\w*",
    r"kahan", r"kaha", r"kidhar", r"kab", r"aayega", r"ayega", r"aaega", r"aega", r"milega", r"pahunch\w*",
    r"pohoch\w*", r"nahi\s+(?:aaya|aya|mila)", r"abhi\s+tak", r"courier",
)

# Things this agent cannot do itself (cancel, exchange, address change...). A person handles them.
OTHER_REQUEST = _words(
    r"cancel\w*", r"exchange", r"replace\w*", r"replacement", r"change\s+(?:the\s+|my\s+)?address", r"address\s+change",
    r"wrong\s+address", r"invoice", r"bill", r"gst", r"discount", r"coupon", r"badal\w*", r"complain\w*",
)

# General questions that need no action on an order ("what's your refund policy?", "refund kitne din mein aata hai?").
QUESTION = _words(
    r"polic(?:y|ies)", r"how\s+many\s+days", r"how\s+long", r"how\s+much\s+time", r"kitne\s+din", r"kitna\s+time",
    r"kitne\s+dino", r"kab\s+tak\s+(?:refund|paisa|paise)", r"rules?\s+(?:for|on|about)\s+(?:refunds?|returns?)",
    r"how\s+do\s+(?:i|you|refunds?)", r"how\s+does\s+\w+\s+work", r"what\s+can\s+you\s+(?:do|help)",
    r"can\s+i\s+(?:return|get\s+a\s+refund)", r"is\s+there\s+a\s+(?:refund|return)", r"refund\s+window",
    r"return\s+window", r"terms",
)

GREETING = _words(r"hi+", r"hello+", r"hey+", r"namaste", r"namaskar", r"good\s+(?:morning|afternoon|evening)")
THANKS = _words(r"thanks?", r"thank\s+you", r"thx", r"ty", r"dhanyavaad", r"dhanyawad", r"shukriya", r"ok(?:ay)?",
                r"bye", r"great", r"cool", r"got\s+it", r"theek\s+hai", r"thik\s+hai")

# Why the customer wants a refund, for the approval request. We never pass the customer's raw words on.
_REASONS = [
    (_words(r"broken", r"broke", r"damaged?", r"torn", r"cracked", r"defective", r"faulty", r"not\s+working",
            r"doesn'?t\s+work", r"leak\w*", r"toot\w*", r"phat\w*", r"kharab", r"dented"), "item arrived damaged or faulty"),
    (_words(r"wrong\s+(?:item|product|size|colou?r)", r"different\s+(?:item|product)", r"galat"), "wrong item received"),
    (_words(r"missing", r"not\s+in\s+the\s+box", r"incomplete"), "item missing from the order"),
    (_words(r"quality", r"not\s+as\s+(?:described|shown)", r"fake", r"duplicate"), "item not as described"),
]


def refund_reason(text: str) -> str:
    for pattern, reason in _REASONS:
        if pattern.search(text):
            return reason
    return "customer asked for a refund"


@dataclass
class Signals:
    """What the rules found in one message."""
    order_ids: list[str] = field(default_factory=list)
    amount: float | None = None
    fraction: bool = False
    injection: bool = False
    angry: bool = False
    human: bool = False
    refund: bool = False
    track: bool = False
    other: bool = False
    question: bool = False
    small_talk: bool = False

    @property
    def intent(self) -> str | None:
        """The main thing the customer wants, if the rules can tell: "question", "refund", "track", "other" or None.

        A general question only counts when no order id is named ("how long will BL-12345 take?" is about an order)
        and it is not about a delivery ("how long will my order take?" needs the order id to answer).
        """
        if self.question and not self.order_ids and not self.track:
            return "question"
        return self.action

    @property
    def action(self) -> str | None:
        """What the customer wants done to an order: "refund", "track", "other" or None (ignores general questions).
        Used for earlier messages: "how do refunds work?" then "ok, BL-12345" means a refund."""
        if self.refund:
            return "refund"
        if self.track:
            return "track"
        if self.other:
            return "other"
        return None


def read(text: str) -> Signals:
    """Run every rule over one message."""
    text = text or ""
    return Signals(
        order_ids=find_order_ids(text), amount=find_amount(text), fraction=names_a_fraction(text),
        injection=bool(INJECTION.search(text)), angry=bool(ANGRY.search(text)), human=bool(HUMAN.search(text)),
        refund=bool(REFUND.search(text)), track=bool(TRACK.search(text)), other=bool(OTHER_REQUEST.search(text)),
        question=bool(QUESTION.search(text)), small_talk=bool(GREETING.search(text) or THANKS.search(text)),
    )
