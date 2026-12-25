"""Deterministic intent recognition + slot extraction (zh/en).

This is the offline fallback that makes the whole system runnable and
testable without any LLM API key.  An optional OpenAI-compatible model can
be plugged in via environment variables (see ``app/llm.py``), but routing
decisions that affect business writes always stay in deterministic code.
"""
from __future__ import annotations

import re

# keyword -> weight, per intent.  Longer / more specific phrases weigh more.
INTENT_KEYWORDS: dict[str, dict[str, int]] = {
    "human": {
        "人工客服": 3, "转人工": 3, "真人": 3, "人工": 2,
        "human agent": 3, "real person": 3, "talk to a human": 3, "human": 1,
    },
    "aftersales": {
        "退款": 3, "退货": 3, "换货": 3, "售后": 3, "保修": 2, "维修": 2,
        "破损": 2, "损坏": 2, "投诉": 2, "工单": 2, "退换": 3,
        "refund": 3, "return": 2, "exchange": 3, "warranty": 2,
        "damaged": 2, "broken": 2, "complaint": 2, "after-sales": 3,
        "after sales": 3, "repair": 2,
    },
    "logistics": {
        "物流": 3, "快递": 3, "包裹": 2, "运单": 3, "清关": 3, "海关": 2,
        "配送": 3, "时效": 2,
        "到哪": 2, "派送": 2, "签收": 2, "运输": 2,
        "tracking": 3, "track": 2, "shipment": 3, "parcel": 2,
        "track my order": 4, "track this order": 4, "where is my order": 4,
        "查物流": 3, "我的包裹": 3,
        "customs": 3, "delivery status": 3, "where is my package": 3,
        "carrier": 2, "delivery": 2, "shipping": 2, "package": 1,
    },
    "order": {
        "订单状态": 3, "订单": 2, "付款": 2, "支付状态": 3, "取消订单": 3,
        "发货了吗": 2, "下单": 1,
        "order status": 3, "my order": 2, "order": 1, "cancel my order": 3,
        "payment status": 3, "has it shipped": 2,
    },
    "product": {
        "商品": 2, "产品": 2, "价格": 2, "多少钱": 2, "规格": 2, "库存": 2,
        "推荐": 2, "耳机": 2, "充电器": 2, "手表": 2, "音箱": 2, "键盘": 2,
        "除臭": 3, "浓缩液": 3, "喷雾瓶": 3, "猫砂": 2, "宠物": 2, "稀释": 3, "细雾": 2, "补充装": 2,
        "防水": 1, "续航": 1, "颜色": 1, "尺寸": 1,
        "运费": 2, "免邮": 2, "优惠券": 2, "优惠码": 2, "包邮": 2,
        "price": 2, "product": 2, "stock": 2, "recommend": 2,
        "shipping fee": 2, "free shipping": 2, "coupon": 2, "promo code": 2,
        "earbuds": 2, "charger": 2, "watch": 2, "speaker": 2,
        "odor": 3, "concentrate": 3, "spray bottle": 3, "litter": 2, "dilution": 3, "dilute": 3, "refill": 2, "pet": 1,
        "keyboard": 2, "waterproof": 1, "battery life": 1, "color": 1,
    },
}

# tie-break priority: safety / write intents first
_PRIORITY = ["human", "aftersales", "logistics", "order", "product"]

ORDER_ID_RE = re.compile(r"\bORD-\d{4}\b", re.IGNORECASE)
TRACKING_RE = re.compile(r"\bTRK[A-Z0-9]{6,}\b", re.IGNORECASE)

ACTION_WORDS = [
    "申请", "我要", "帮我", "请帮", "创建", "提交", "办理",
    "i want", "please", "request", "apply", "create", "start a",
]
POLICY_WORDS = [
    "政策", "多久", "几天", "规则", "怎么算", "可以吗", "支持吗",
    "policy", "how long", "how many days", "what is the", "do you",
]


def detect_language(text: str) -> str:
    return "zh" if re.search(r"[\u4e00-\u9fff]", text or "") else "en"


def classify_intent(text: str) -> tuple[str, float, dict[str, int]]:
    """Return (intent, confidence 0..1, raw scores)."""
    lowered = (text or "").lower()
    scores: dict[str, int] = {}
    for intent, keywords in INTENT_KEYWORDS.items():
        score = 0
        for kw, weight in keywords.items():
            if kw in lowered:
                score += weight
        if score:
            scores[intent] = score
    if not scores:
        return "unknown", 0.0, scores
    best = max(_PRIORITY, key=lambda i: (scores.get(i, 0), -_PRIORITY.index(i)))
    total = sum(scores.values())
    confidence = round(scores[best] / total, 3) if total else 0.0
    return best, confidence, scores


def extract_slots(text: str) -> dict[str, str]:
    slots: dict[str, str] = {}
    m = ORDER_ID_RE.search(text or "")
    if m:
        slots["order_id"] = m.group(0).upper()
    m = TRACKING_RE.search(text or "")
    if m:
        slots["tracking_no"] = m.group(0).upper()
    return slots


def is_write_request(text: str, intent: str) -> bool:
    """True when an after-sales message asks to *do* something (write op),
    as opposed to asking about policy.  Write ops require human approval."""
    if intent != "aftersales":
        return False
    lowered = (text or "").lower()
    has_action = any(w in lowered for w in ACTION_WORDS)
    has_policy = any(w in lowered for w in POLICY_WORDS)
    has_order = bool(ORDER_ID_RE.search(text or ""))
    if has_policy and not has_action:
        return False
    return has_action or has_order
