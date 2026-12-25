def test_order_tool_ownership_check(service):
    ok = service.db.get_order("ORD-1001", "user-1001")
    assert ok["ok"] and ok["order"]["status"] == "shipped"
    denied = service.db.get_order("ORD-2001", "user-1001")
    assert not denied["ok"] and denied["error"] == "ownership_mismatch"
    missing = service.db.get_order("ORD-9999", "user-1001")
    assert not missing["ok"] and missing["error"] == "order_not_found"


def test_logistics_tool(service):
    result = service.db.get_logistics("ORD-1001", "user-1001")
    assert result["ok"]
    assert result["logistics"]["tracking_no"] == "TRKUS88291034"


def test_ticket_idempotent(service):
    kwargs = dict(user_id="user-1001", order_id="ORD-1002", ticket_type="refund",
                  reason="test", idempotency_key="key-1")
    first = service.db.create_ticket(**kwargs)
    second = service.db.create_ticket(**kwargs)
    assert first["ok"] and second["ok"]
    assert first["ticket"]["ticket_id"] == second["ticket"]["ticket_id"]
    assert second["deduplicated"] is True
    assert len(service.db.list_tickets()) == 1


def test_graph_routes_to_logistics(service):
    r = service.chat("查一下订单 ORD-1001 的物流", "user-1001", "t-log")
    assert r["intent"] == "logistics" and r["agent"] == "logistics"
    assert r["status"] == "completed" and "TRKUS88291034" in r["answer"]


def test_graph_product_with_citations(service):
    r = service.chat("退货期限是多久", "user-1001", "t-policy")
    assert r["status"] == "completed"
    assert r["citations"] and "[KB-" in r["answer"]


def test_clarification_then_slot_fill(service):
    r1 = service.chat("帮我查订单", "user-1001", "t-clarify")
    assert r1["status"] == "clarification"
    r2 = service.chat("ORD-1001", "user-1001", "t-clarify")
    assert r2["status"] == "completed" and "ORD-1001" in r2["answer"]


def test_ownership_denied_in_chat(service):
    r = service.chat("订单 ORD-2001 是什么状态", "user-1001", "t-denied")
    assert r["status"] == "denied"
    assert "SKU-1006" not in r["answer"]  # no leak of other user's items


def test_interrupt_resume_refund_approved(service):
    r = service.chat("我要申请订单 ORD-1002 退款", "user-1001", "t-refund")
    assert r["status"] == "pending_approval"
    assert r["pending_action"]["type"] == "refund"
    assert service.db.list_tickets() == []  # no write before approval
    r2 = service.resume("t-refund", approved=True)
    assert r2["status"] == "completed" and r2["ticket_id"].startswith("TCK-")
    assert len(service.db.list_tickets()) == 1


def test_interrupt_resume_rejected_no_ticket(service):
    r = service.chat("please request a refund for order ORD-1004", "user-1001", "t-rej")
    assert r["status"] == "pending_approval"
    r2 = service.resume("t-rej", approved=False)
    assert r2["status"] == "cancelled"
    assert service.db.list_tickets() == []


def test_human_escalation(service):
    r = service.chat("转人工客服", "user-1001", "t-human")
    assert r["status"] == "escalated" and r["agent"] == "human_review"


def test_unknown_clarification(service):
    r = service.chat("今天天气怎么样", "user-1001", "t-unknown")
    assert r["status"] == "clarification"
