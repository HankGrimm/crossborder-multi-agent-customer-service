"""LangGraph multi-agent workflow (original implementation).

Architecture pattern (supervisor + specialists, shared state, conditional
edges, checkpointer, interrupt-before-write) follows common LangGraph
practice; all code here is written for this thesis project.  Reference
projects are cited in README.md.

Flow:
    START -> supervisor --(conditional)--> product / order / logistics /
             aftersales / escalate / clarify -> END
             aftersales --(write request)--> human_review (interrupt)
             human_review -> END (ticket created only after approval)
"""
from __future__ import annotations

import hashlib

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .db import BusinessDB
from .intent import classify_intent, detect_language, extract_slots, is_write_request
from .llm import maybe_polish
from .rag import HybridRetriever
from .state import SupportState

MAX_CLARIFY_RETRIES = 2
LOW_CONFIDENCE = 0.12

_T = {
    "zh": {
        "clarify_order": "为了帮您查询，请提供订单号（格式如 ORD-1001）。",
        "clarify_aftersales": "为了帮您办理售后，请提供订单号（格式如 ORD-1001）和问题说明。",
        "not_found": "没有查到订单 {oid}，请核对订单号后再试。",
        "denied": "订单 {oid} 不属于当前账户，出于安全原因无法展示详情。如需帮助可转人工核实身份。",
        "escalate": "已为您转接人工客服，并附上本次对话摘要，人工客服将尽快跟进。",
        "unknown": "抱歉，我还没有完全理解您的问题。您可以问我商品、订单、物流或售后相关的问题，或输入“转人工”。",
        "low_conf": "我找到的信息可能不完全匹配您的问题。您可以补充更多细节，或输入“转人工”由人工客服处理。相关参考：",
        "ticket_created": "已为您创建售后工单 {tid}（订单 {oid}，类型：{type}），客服将在1个工作日内跟进处理。",
        "ticket_cancelled": "已取消本次售后申请，未创建工单。如需继续办理请重新告诉我。",
        "approval_ask": "即将为订单 {oid} 创建{type}工单，需要人工审核确认后执行。",
    },
    "en": {
        "clarify_order": "To look that up, please provide your order id (e.g. ORD-1001).",
        "clarify_aftersales": "To start an after-sales request, please provide your order id (e.g. ORD-1001) and describe the issue.",
        "not_found": "Order {oid} was not found. Please double-check the order id.",
        "denied": "Order {oid} does not belong to the current account, so details cannot be shown for security reasons. A human agent can verify your identity.",
        "escalate": "You are being transferred to a human agent with a summary of this conversation. They will follow up shortly.",
        "unknown": "Sorry, I did not fully understand. You can ask about products, orders, shipping or after-sales, or type 'human agent'.",
        "low_conf": "The information I found may not fully match your question. Please add more detail, or type 'human agent'. Related reference:",
        "ticket_created": "After-sales ticket {tid} has been created for order {oid} (type: {type}). Support will follow up within 1 business day.",
        "ticket_cancelled": "The after-sales request was cancelled and no ticket was created. Let me know if you would like to continue.",
        "approval_ask": "A {type} ticket for order {oid} is ready and needs human approval before it is created.",
    },
}


def _t(lang: str, key: str, **kw) -> str:
    return _T.get(lang, _T["en"])[key].format(**kw)


class SupportService:
    """Owns the compiled graph, retriever and mock business DB."""

    def __init__(self, db_path: str | None = None):
        self.db = BusinessDB(db_path)
        from .store import StoreService

        self.store = StoreService(self.db)  # same DB as the agent tools
        self.retriever = HybridRetriever()
        self.sessions: dict[str, dict] = {}
        self.graph = self._build_graph()

    # -- page context ------------------------------------------------------
    def _validate_context(self, state: SupportState) -> tuple[dict, list[str]]:
        """Validate storefront page_context server-side.

        Product data is public; an order id from the page is only used when
        it belongs to the current user (otherwise marked denied and never
        leaked); cart contents are re-priced from the DB, frontend prices
        and statuses are ignored.
        """
        raw = state.get("page_context") or {}
        if not isinstance(raw, dict):
            raw = {}
        ctx: dict = {
            "page_type": str(raw.get("page_type") or "")[:32],
            "locale": raw.get("locale") if raw.get("locale") in ("zh", "en") else None,
            "currency": raw.get("currency")
            if raw.get("currency") in ("USD", "CNY", "EUR") else "USD",
            "country": str(raw.get("country") or "")[:8],
        }
        used: list[str] = []
        product_id = raw.get("product_id")
        if product_id:
            product = self.db.get_product(str(product_id))
            if product and product.get("active", 1):
                variants = self.db.get_variants(product["sku"])
                variant = next(
                    (v for v in variants
                     if v["variant_id"] == raw.get("variant_id")), None)
                ctx["product"] = {**product, "variants": variants,
                                  "variant": variant,
                                  "stock": sum(v["stock"] for v in variants)}
                used.append(f"context:product:{product['sku']}")
        order_id = raw.get("order_id")
        if order_id:
            check = self.db.get_order(str(order_id), state.get("user_id", ""))
            if check["ok"]:
                ctx["order"] = check["order"]
                used.append(f"context:order:{order_id}")
            else:
                ctx["order_denied"] = str(order_id)
                used.append("context:order:denied")
        cart = raw.get("cart") or {}
        variant_ids = []
        if isinstance(cart, dict):
            variant_ids = cart.get("variant_ids") or cart.get("items") or []
        if isinstance(variant_ids, list) and variant_ids:
            lines, subtotal = [], 0.0
            for entry in variant_ids[:20]:
                vid = entry.get("variant_id") if isinstance(entry, dict) else entry
                qty = int(entry.get("qty", 1)) if isinstance(entry, dict) else 1
                variant = self.db.get_variant(str(vid)) if vid else None
                if variant:
                    unit = round(variant["base_price_usd"]
                                 + (variant["price_delta_usd"] or 0), 2)
                    subtotal += unit * max(qty, 0)
                    lines.append({"variant_id": vid, "qty": qty,
                                  "unit_price_usd": unit})
            if lines:
                ctx["cart"] = {"lines": lines,
                               "subtotal_usd": round(subtotal, 2),
                               "count": sum(l["qty"] for l in lines)}
                used.append("context:cart")
        if ctx["page_type"] in ("cart", "checkout") and "cart" not in ctx:
            used.append(f"context:{ctx['page_type']}")
        return ctx, used

    # -- nodes -----------------------------------------------------------
    def _supervisor(self, state: SupportState) -> dict:
        message = state.get("message", "")
        ctx, context_used = self._validate_context(state)
        lang = ctx.get("locale") or detect_language(message)
        intent, conf, _scores = classify_intent(message)
        slots = dict(state.get("slots") or {})
        slots.update(extract_slots(message))
        # order page context fills the order slot (ownership already checked)
        if ctx.get("order") and not slots.get("order_id"):
            slots["order_id"] = ctx["order"]["order_id"]
        if ctx.get("order_denied") and not slots.get("order_id") and \
                intent in ("order", "logistics", "aftersales"):
            # routed to the specialist tool, which denies without leaking
            slots["order_id"] = ctx["order_denied"]
        # cart / checkout questions about fees & coupons go to product agent
        lowered = message.lower()
        if ctx["page_type"] in ("cart", "checkout") and any(
                w in lowered for w in ("运费", "免邮", "包邮", "优惠券",
                                       "优惠码", "shipping fee",
                                       "free shipping", "coupon",
                                       "promo code", "多久到", "delivery")):
            intent, conf = "product", max(conf, 0.8)
        # a bare order id in reply to a clarification keeps previous intent
        if intent == "unknown" and slots.get("order_id") and state.get("intent"):
            intent = state["intent"]
            conf = 0.6
        retry = int(state.get("retry_count") or 0)
        trace = list(state.get("trace") or []) + context_used \
            + [f"supervisor:{intent}"]
        return {
            "language": lang, "intent": intent, "slots": slots,
            "confidence": conf, "retry_count": retry, "trace": trace,
            "citations": [], "pending_action": {}, "ticket_id": "",
            "context": ctx, "context_used": context_used,
        }

    _INFO_MARKERS = [
        "时效", "多久", "怎么办", "延迟", "丢失", "失败", "没更新", "规则",
        "政策", "how long", "what happens", "delayed", "lost", "failed",
        "policy", "delivery to", "how do i",
    ]

    @classmethod
    def _is_info_question(cls, message: str) -> bool:
        lowered = (message or "").lower()
        return any(m in lowered for m in cls._INFO_MARKERS)

    @classmethod
    def _is_write(cls, state: SupportState) -> bool:
        """Write request, including order-page context ("请帮我退货" on an
        order page needs no typed order id; policy questions stay reads)."""
        message = state.get("message", "")
        if is_write_request(message, "aftersales"):
            return True
        ctx = state.get("context") or {}
        if not (ctx.get("order") or ctx.get("order_denied")):
            return False
        lowered = message.lower()
        if any(w in lowered for w in ("政策", "多久", "几天", "规则",
                                      "policy", "how long", "how many")):
            return False
        return any(w in lowered for w in
                   ("退款", "退货", "换货", "refund", "return", "exchange"))

    @classmethod
    def _route(cls, state: SupportState) -> str:
        intent = state.get("intent", "unknown")
        slots = state.get("slots") or {}
        retry = int(state.get("retry_count") or 0)
        if intent == "human":
            return "escalate"
        if intent in ("order", "logistics") and not slots.get("order_id"):
            # policy / general information questions are answered from the
            # knowledge base; only concrete lookups need an order id
            if cls._is_info_question(state.get("message", "")):
                return intent
            return "clarify" if retry < MAX_CLARIFY_RETRIES else "escalate"
        if intent == "aftersales" and cls._is_write(state) \
                and not slots.get("order_id"):
            return "clarify" if retry < MAX_CLARIFY_RETRIES else "escalate"
        if intent in ("product", "order", "logistics", "aftersales"):
            return intent
        return "unknown"

    def _rag_answer(self, state: SupportState, agent: str) -> dict:
        lang = state.get("language", "en")
        results = self.retriever.search(state.get("message", ""), language=lang, top_k=5)
        conf = self.retriever.confidence(results)
        citations = [{"id": r["id"], "title": r["title"], "score": r["score"]}
                     for r in results[:3]]
        if not results or conf < LOW_CONFIDENCE:
            top = results[0] if results else None
            ref = f" [{top['id']}] {top['content']}" if top else ""
            return {
                "agent": agent, "status": "clarification", "confidence": conf,
                "citations": citations,
                "answer": maybe_polish(_t(lang, "low_conf") + ref, lang),
                "trace": list(state.get("trace") or []) + [f"{agent}:low_confidence"],
            }
        top = results[0]
        answer = f"{top['content']} [{top['id']}]"
        if agent != "product":
            prefix = self._context_product_info(state)
            if prefix:
                answer = prefix + " " + answer
        return {
            "agent": agent, "status": "completed", "confidence": conf,
            "citations": citations,
            "answer": maybe_polish(answer, lang),
            "trace": list(state.get("trace") or []) + [f"{agent}:rag"],
        }

    def _context_product_info(self, state: SupportState) -> str:
        """Product-page facts (server data) prepended to policy answers."""
        ctx = state.get("context") or {}
        p = ctx.get("product")
        if not p:
            return ""
        lang = state.get("language", "en")
        variant = p.get("variant")
        price = p["price_usd"] + ((variant or {}).get("price_delta_usd") or 0)
        if lang == "zh":
            label = f"（{(variant or {}).get('label_zh')}）" if variant else ""
            return (f"您正在看的 {p['name_zh']}{label}（{p['sku']}）售价 "
                    f"${price:.2f}，库存 {p['stock']} 件；"
                    f"{p.get('specs_zh') or p['description']}。"
                    f"标准配送 7-12 个工作日，满 $100 免运费，签收后 30 天内可退货。")
        label = f" ({(variant or {}).get('label_en')})" if variant else ""
        return (f"The {p['name_en']}{label} ({p['sku']}) you are viewing is "
                f"${price:.2f} with {p['stock']} in stock; "
                f"{p.get('specs_en') or p['description']}. Standard delivery "
                f"takes 7-12 business days, free over $100, with 30-day returns.")

    def _context_cart_info(self, state: SupportState) -> str:
        ctx = state.get("context") or {}
        cart = ctx.get("cart")
        lang = state.get("language", "en")
        if not cart:
            if lang == "zh":
                return ("标准配送运费 $6.99，订单满 $100 免运费；优惠券 "
                        "WELCOME10 满 $50 享 9 折、FREESHIP 满 $50 免运费，"
                        "结账时输入即可。")
            return ("Standard shipping is $6.99 and free on orders over $100. "
                    "Coupons: WELCOME10 (10% off over $50) and FREESHIP "
                    "(free shipping over $50), applied at checkout.")
        subtotal = cart["subtotal_usd"]
        remaining = max(0.0, 100.0 - subtotal)
        if lang == "zh":
            ship = "已达到满 $100 免运费" if remaining == 0 else \
                f"还差 ${remaining:.2f} 满 $100 免运费（标准配送运费 $6.99）"
            return (f"您购物车里有 {cart['count']} 件商品，小计 ${subtotal:.2f}，"
                    f"{ship}。优惠券 WELCOME10 满 $50 享 9 折、FREESHIP 满 "
                    f"$50 免运费；标准配送 7-12 个工作日。")
        ship = "qualifies for free standard shipping" if remaining == 0 else \
            f"is ${remaining:.2f} away from free shipping over $100 " \
            f"(standard shipping $6.99)"
        return (f"Your cart has {cart['count']} item(s), subtotal "
                f"${subtotal:.2f}, and {ship}. Coupons: WELCOME10 (10% off "
                f"over $50), FREESHIP (free shipping over $50). Standard "
                f"delivery takes 7-12 business days.")

    def _product(self, state: SupportState) -> dict:
        lang = state.get("language", "en")
        message = state.get("message", "")
        ctx = state.get("context") or {}
        if ctx.get("page_type") in ("cart", "checkout"):
            base = self._rag_answer(state, "product")
            base["answer"] = maybe_polish(
                self._context_cart_info(state) + " " + base["answer"], lang)
            base["status"] = "completed"
            base["trace"] = list(state.get("trace") or []) + ["product:cart_context"]
            return base
        # try catalogue match on distinctive tokens first
        hits = []
        for p in self.db.list_products():
            names = (p["name_zh"] + " " + p["name_en"]).lower()
            if any(tok in message.lower() for tok in
                   ["除臭", "浓缩液", "喷雾", "猫砂", "补充装", "量杯盖",
                    "odor", "concentrate", "spray", "litter", "refill",
                    "耳机", "earbuds", "charger", "watch", "keyboard"]
                   if tok in names):
                hits.append(p)
        if not hits and ctx.get("product"):
            hits = [ctx["product"]]
        base = self._rag_answer(state, "product")
        if hits:
            p = hits[0]
            name = p["name_zh"] if lang == "zh" else p["name_en"]
            stock = (f"库存 {p['stock']} 件" if lang == "zh"
                     else f"{p['stock']} in stock") if p["stock"] else \
                    ("暂时缺货，可登记到货通知" if lang == "zh"
                     else "currently out of stock; restock notification available")
            info = (f"{name}（{p['sku']}）：${p['price_usd']:.2f}，{stock}。{p['description']}。"
                    if lang == "zh" else
                    f"{name} ({p['sku']}): ${p['price_usd']:.2f}, {stock}. {p['description']}.")
            base["answer"] = maybe_polish(info + " " + base["answer"], lang)
            base["status"] = "completed"
            base["tool_result"] = {"product": p}
        return base

    def _order(self, state: SupportState) -> dict:
        lang = state.get("language", "en")
        oid = (state.get("slots") or {}).get("order_id")
        if not oid:
            return self._rag_answer(state, "order")
        result = self.db.get_order(oid, state.get("user_id", ""))
        trace = list(state.get("trace") or []) + ["order:tool"]
        if not result["ok"]:
            key = "denied" if result["error"] == "ownership_mismatch" else "not_found"
            return {"agent": "order", "status": "denied" if key == "denied" else "clarification",
                    "answer": _t(lang, key, oid=oid), "tool_result": result, "trace": trace}
        o = result["order"]
        answer = (f"订单 {oid} 状态：{o['status']}，金额 ${o['total_usd']:.2f} {o['currency']}，"
                  f"收货国家/地区 {o['country']}，商品 {o['items']}，下单日期 {o['created_at']}。"
                  if lang == "zh" else
                  f"Order {oid} is {o['status']}: ${o['total_usd']:.2f} {o['currency']}, "
                  f"destination {o['country']}, items {o['items']}, placed {o['created_at']}.")
        return {"agent": "order", "status": "completed", "confidence": 0.95,
                "answer": maybe_polish(answer, lang), "tool_result": result, "trace": trace}

    def _logistics(self, state: SupportState) -> dict:
        lang = state.get("language", "en")
        oid = (state.get("slots") or {}).get("order_id")
        if not oid:
            return self._rag_answer(state, "logistics")
        result = self.db.get_logistics(oid, state.get("user_id", ""))
        trace = list(state.get("trace") or []) + ["logistics:tool"]
        if not result["ok"]:
            key = "denied" if result["error"] == "ownership_mismatch" else "not_found"
            return {"agent": "logistics", "status": "denied" if key == "denied" else "clarification",
                    "answer": _t(lang, key, oid=oid), "tool_result": result, "trace": trace}
        lg = result["logistics"]
        answer = (f"订单 {oid} 物流状态：{lg['status']}，当前位置 {lg['location']}，"
                  f"承运商 {lg['carrier'] or '待分配'}，运单号 {lg['tracking_no'] or '暂无'}，"
                  f"预计送达 {lg['eta']}（最近更新 {lg['last_update']}）。"
                  if lang == "zh" else
                  f"Order {oid} shipment is {lg['status']}, currently at {lg['location']}, "
                  f"carrier {lg['carrier'] or 'to be assigned'}, tracking {lg['tracking_no'] or 'pending'}, "
                  f"ETA {lg['eta']} (updated {lg['last_update']}).")
        return {"agent": "logistics", "status": "completed", "confidence": 0.95,
                "answer": maybe_polish(answer, lang), "tool_result": result, "trace": trace}

    def _aftersales(self, state: SupportState) -> dict:
        lang = state.get("language", "en")
        message = state.get("message", "")
        if self._is_write(state):
            oid = (state.get("slots") or {}).get("order_id", "")
            if oid:  # ownership check before asking for approval
                check = self.db.get_order(oid, state.get("user_id", ""))
                if not check["ok"]:
                    key = "denied" if check["error"] == "ownership_mismatch" \
                        else "not_found"
                    return {"agent": "aftersales",
                            "status": "denied" if key == "denied"
                            else "clarification",
                            "answer": _t(lang, key, oid=oid),
                            "tool_result": check,
                            "trace": list(state.get("trace") or [])
                            + ["aftersales:denied"]}
            ticket_type = "refund" if ("退款" in message or "refund" in message.lower()) else \
                "return" if ("退货" in message or "return" in message.lower()) else "aftersales"
            pending = {
                "action": "create_ticket", "order_id": oid, "type": ticket_type,
                "reason": message,
                "idempotency_key": hashlib.sha256(
                    f"{state.get('user_id')}|{oid}|{ticket_type}|{message}".encode()
                ).hexdigest()[:24],
            }
            return {
                "agent": "aftersales", "status": "pending_approval",
                "pending_action": pending,
                "answer": _t(lang, "approval_ask", oid=oid, type=ticket_type),
                "trace": list(state.get("trace") or []) + ["aftersales:pending_approval"],
            }
        return self._rag_answer(state, "aftersales")

    def _human_review(self, state: SupportState) -> dict:
        """Interrupt before any business write; resume with True/False."""
        lang = state.get("language", "en")
        pending = state.get("pending_action") or {}
        decision = interrupt({
            "type": "human_approval",
            "pending_action": pending,
            "prompt": _t(lang, "approval_ask",
                         oid=pending.get("order_id", ""), type=pending.get("type", "")),
        })
        trace = list(state.get("trace") or []) + [f"human_review:{bool(decision)}"]
        if not decision:
            return {"agent": "human_review", "status": "cancelled", "approved": False,
                    "pending_action": {}, "answer": _t(lang, "ticket_cancelled"),
                    "trace": trace}
        result = self.db.create_ticket(
            user_id=state.get("user_id", ""),
            order_id=pending.get("order_id") or None,
            ticket_type=pending.get("type", "aftersales"),
            reason=pending.get("reason", ""),
            idempotency_key=pending.get("idempotency_key", ""),
        )
        if not result["ok"]:
            key = "denied" if result["error"] == "ownership_mismatch" else "not_found"
            return {"agent": "human_review", "status": "denied", "approved": True,
                    "pending_action": {}, "tool_result": result,
                    "answer": _t(lang, key, oid=pending.get("order_id", "")), "trace": trace}
        ticket = result["ticket"]
        return {
            "agent": "human_review", "status": "completed", "approved": True,
            "pending_action": {}, "ticket_id": ticket["ticket_id"],
            "tool_result": result,
            "answer": _t(lang, "ticket_created", tid=ticket["ticket_id"],
                         oid=pending.get("order_id", ""), type=pending.get("type", "")),
            "trace": trace,
        }

    def _clarify(self, state: SupportState) -> dict:
        lang = state.get("language", "en")
        key = "clarify_aftersales" if state.get("intent") == "aftersales" else "clarify_order"
        return {
            "agent": "clarify", "status": "clarification",
            "retry_count": int(state.get("retry_count") or 0) + 1,
            "answer": _t(lang, key),
            "trace": list(state.get("trace") or []) + ["clarify"],
        }

    def _escalate(self, state: SupportState) -> dict:
        lang = state.get("language", "en")
        summary = (f"intent={state.get('intent')} slots={state.get('slots')} "
                   f"message={state.get('message', '')[:200]}")
        handoff = self.db.create_handoff(
            state.get("thread_id", ""), state.get("user_id", ""),
            state.get("intent", ""), summary)
        return {
            "agent": "human_review", "status": "escalated",
            "answer": _t(lang, "escalate"),
            "tool_result": {"handoff": handoff, "handoff_summary": {
                "intent": state.get("intent"), "slots": state.get("slots"),
                "last_message": state.get("message")}},
            "trace": list(state.get("trace") or []) + ["escalate"],
        }

    def _unknown(self, state: SupportState) -> dict:
        # fall back to knowledge search before giving up
        base = self._rag_answer(state, "product")
        if base["status"] == "completed" and base["confidence"] >= 0.35:
            return base
        lang = state.get("language", "en")
        return {"agent": "supervisor", "status": "clarification", "confidence": 0.0,
                "citations": base.get("citations", []),
                "answer": _t(lang, "unknown"),
                "trace": list(state.get("trace") or []) + ["unknown"]}

    # -- graph -----------------------------------------------------------
    def _build_graph(self):
        g = StateGraph(SupportState)
        g.add_node("supervisor", self._supervisor)
        g.add_node("product", self._product)
        g.add_node("order", self._order)
        g.add_node("logistics", self._logistics)
        g.add_node("aftersales", self._aftersales)
        g.add_node("human_review", self._human_review)
        g.add_node("clarify", self._clarify)
        g.add_node("escalate", self._escalate)
        g.add_node("unknown", self._unknown)
        g.add_edge(START, "supervisor")
        g.add_conditional_edges("supervisor", self._route, {
            "product": "product", "order": "order", "logistics": "logistics",
            "aftersales": "aftersales", "clarify": "clarify",
            "escalate": "escalate", "unknown": "unknown",
        })
        g.add_conditional_edges(
            "aftersales",
            lambda s: "human_review" if s.get("status") == "pending_approval" else END,
            {"human_review": "human_review", END: END},
        )
        for node in ("product", "order", "logistics", "human_review",
                     "clarify", "escalate", "unknown"):
            g.add_edge(node, END)
        return g.compile(checkpointer=MemorySaver())

    # -- public API --------------------------------------------------------
    def chat(self, message: str, user_id: str, thread_id: str,
             page_context: dict | None = None) -> dict:
        config = {"configurable": {"thread_id": thread_id}}
        result = self.graph.invoke(
            {"message": message, "user_id": user_id, "thread_id": thread_id,
             "page_context": page_context or {}}, config)
        return self._present(thread_id, result)

    def resume(self, thread_id: str, approved: bool) -> dict:
        from langgraph.types import Command

        config = {"configurable": {"thread_id": thread_id}}
        result = self.graph.invoke(Command(resume=approved), config)
        return self._present(thread_id, result)

    def _present(self, thread_id: str, result: dict) -> dict:
        interrupts = result.get("__interrupt__") or []
        pending = None
        status = result.get("status", "")
        if interrupts:
            status = "pending_approval"
            value = interrupts[0].value if hasattr(interrupts[0], "value") else interrupts[0]
            pending = value.get("pending_action") if isinstance(value, dict) else value
        out = {
            "thread_id": thread_id,
            "intent": result.get("intent", ""),
            "agent": result.get("agent", ""),
            "language": result.get("language", ""),
            "answer": result.get("answer", ""),
            "citations": result.get("citations", []),
            "confidence": result.get("confidence", 0.0),
            "status": status,
            "slots": result.get("slots", {}),
            "ticket_id": result.get("ticket_id", ""),
            "pending_action": pending,
            "trace": result.get("trace", []),
            "context_used": result.get("context_used", []),
        }
        self.sessions[thread_id] = {
            "thread_id": thread_id, "intent": out["intent"],
            "agent": out["agent"], "status": status,
            "ticket_id": out["ticket_id"],
        }
        return out
