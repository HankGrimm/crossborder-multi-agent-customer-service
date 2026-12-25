from app.intent import classify_intent, detect_language, extract_slots, is_write_request
from app.knowledge import load_knowledge
from app.rag import HybridRetriever


def test_language_detection():
    assert detect_language("查一下订单") == "zh"
    assert detect_language("track my order") == "en"


def test_intent_routing_zh_en():
    assert classify_intent("查一下订单 ORD-1001 的物流")[0] == "logistics"
    assert classify_intent("what is my order status ORD-1003")[0] == "order"
    assert classify_intent("无线耳机多少钱")[0] == "product"
    assert classify_intent("I want a refund for order ORD-1002")[0] == "aftersales"
    assert classify_intent("转人工客服")[0] == "human"
    assert classify_intent("今天天气怎么样")[0] == "unknown"


def test_slot_extraction():
    slots = extract_slots("订单 ord-1001 运单 TRKUS88291034")
    assert slots == {"order_id": "ORD-1001", "tracking_no": "TRKUS88291034"}


def test_write_request_vs_policy():
    assert is_write_request("我要申请订单 ORD-1002 退款", "aftersales")
    assert not is_write_request("退款多久到账", "aftersales")
    assert not is_write_request("what is the return window policy", "aftersales")


def test_knowledge_base_size_and_languages():
    entries = load_knowledge()
    assert len(entries) >= 60
    assert {e["language"] for e in entries} == {"zh", "en"}


def test_hybrid_retrieval_returns_cited_policy():
    retriever = HybridRetriever()
    results = retriever.search("退货期限是多久", language="zh", top_k=5)
    assert results
    assert results[0]["slug"] == "return-window"
    assert results[0]["id"].startswith("KB-")
    assert retriever.confidence(results) > 0.12


def test_retrieval_english_customs():
    retriever = HybridRetriever()
    results = retriever.search("do I pay customs duties and VAT in Europe",
                               language="en", top_k=5)
    slugs = [r["slug"] for r in results]
    assert "customs-duty" in slugs or "vat-eu" in slugs


def test_retrieval_empty_query():
    assert HybridRetriever().search("") == []
