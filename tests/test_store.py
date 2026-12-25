"""Storefront + embedded-assistant tests (shared DB data loop)."""
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.store import convert


@pytest.fixture()
def client():
    return TestClient(create_app(db_path=":memory:"))


def login(client, email="demo@kubays.example", password="demo1234"):
    r = client.post("/api/auth/login",
                    json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["user"]


def test_register_login_logout(client):
    r = client.post("/api/auth/register", json={
        "email": "new@kubays.example", "password": "secret1", "name": "New"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "customer"
    assert client.get("/api/auth/me").json()["user"]["email"] == "new@kubays.example"
    dup = client.post("/api/auth/register", json={
        "email": "new@kubays.example", "password": "secret1"})
    assert dup.status_code == 409
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").json()["user"] is None
    bad = client.post("/api/auth/login", json={
        "email": "new@kubays.example", "password": "wrong-pass"})
    assert bad.status_code == 401
    login(client, "new@kubays.example", "secret1")


def test_catalogue_search_filter_sort(client):
    data = client.get("/api/products", params={"page_size": 48}).json()
    assert data["total"] >= 6
    cats = {p["category"] for p in data["items"]}
    assert len(cats) >= 3
    audio = client.get("/api/products", params={"category": "odor-care"}).json()
    assert audio["items"] and all(p["category"] == "odor-care"
                                  for p in audio["items"])
    found = client.get("/api/products", params={"q": "除臭"}).json()
    assert any(p["sku"] == "KUB-001" for p in found["items"])
    cheap = client.get("/api/products",
                       params={"sort": "price_asc", "page_size": 48}).json()
    prices = [p["price_usd"] for p in cheap["items"]]
    assert prices == sorted(prices)
    detail = client.get("/api/products/KUB-001").json()
    assert len(detail["variants"]) == 2 and detail["stock"] > 0


def test_currency_conversion(client):
    assert convert(100, "USD") == 100
    assert convert(100, "CNY") == 720
    assert convert(100, "EUR") == 92
    cny = client.get("/api/products/KUB-002",
                     params={"currency": "CNY"}).json()
    assert cny["currency"] == "CNY"
    assert cny["price"] == pytest.approx(cny["price_usd"] * 7.2, abs=0.01)


def test_coupon_discount_math(client):
    client.post("/api/cart/items",
                json={"variant_id": "KUB-001-DBL", "qty": 2})  # 2 x $40.99
    q = client.post("/api/checkout/quote",
                    json={"coupon_code": "WELCOME10"}).json()
    assert q["subtotal_usd"] == 81.98
    assert q["discount_usd"] == 8.2  # 10% of 81.98, rounded
    assert q["shipping_usd"] == 6.99  # below free-shipping threshold
    assert q["total_usd"] == round(81.98 - 8.2 + 6.99, 2)
    ship = client.post("/api/checkout/quote",
                       json={"coupon_code": "FREESHIP"}).json()
    assert ship["shipping_usd"] == 0 and ship["discount_usd"] == 0
    # threshold not met -> 400
    client.patch("/api/cart/items/KUB-001-DBL",
                 json={"variant_id": "KUB-001-DBL", "qty": 0})
    client.post("/api/cart/items",
                json={"variant_id": "KUB-006-1", "qty": 1})  # $4.99
    low = client.post("/api/checkout/quote",
                      json={"coupon_code": "WELCOME10"})
    assert low.status_code == 400
    # free standard shipping over $100 without coupon
    client.post("/api/cart/items",
                json={"variant_id": "KUB-002-3", "qty": 3})  # +3 x $47.99
    q2 = client.post("/api/checkout/quote", json={}).json()
    assert q2["shipping_usd"] == 0


def test_cart_checkout_pay_then_ai_queries_new_order(client):
    client.post("/api/cart/items",
                json={"variant_id": "KUB-001-STD", "qty": 1})  # guest cart
    assert client.post("/api/checkout", json={}).status_code == 401
    login(client)  # guest cart merges into account cart
    cart = client.get("/api/cart").json()
    assert cart["count"] == 1 and cart["subtotal_usd"] == 24.99
    order = client.post("/api/checkout", json={
        "address": {"name": "Demo", "address": "1 Demo St", "city": "LA"},
        "country": "US", "currency": "USD"}).json()
    oid = order["order_id"]
    assert order["status"] == "pending_payment"
    assert order["items_detail"][0]["sku"] == "KUB-001"
    failed = client.post(f"/api/orders/{oid}/pay",
                         json={"outcome": "failure"}).json()
    assert failed["payment_status"] == "failed"
    paid = client.post(f"/api/orders/{oid}/pay",
                       json={"outcome": "success"}).json()
    assert paid["status"] == "processing" and paid["payment_status"] == "paid"
    assert paid["logistics"]["status"] == "preparing" and paid["events"]
    # shared data loop: AI support sees the brand-new store order at once
    r = client.post("/chat", json={
        "message": f"查一下订单 {oid} 的物流", "thread_id": "store-loop"}).json()
    assert r["status"] == "completed" and oid in r["answer"]
    assert "Shenzhen warehouse" in r["answer"]


def test_product_context_chat(client):
    r = client.post("/chat", json={
        "message": "这款怎么稀释？配送要多久，退货政策呢？", "thread_id": "ctx-prod",
        "page_context": {"page_type": "product", "product_id": "KUB-001",
                         "variant_id": "KUB-001-STD", "locale": "zh"}}).json()
    assert "context:product:KUB-001" in r["context_used"]
    assert "context:product:KUB-001" in r["trace"]
    assert "PET ODOR RESET" in r["answer"]


def test_order_context_chat_track_and_return(client):
    login(client)
    r = client.post("/chat", json={
        "message": "track my order", "thread_id": "ctx-order",
        "page_context": {"page_type": "order", "order_id": "ORD-1001",
                         "locale": "en"}}).json()
    assert r["intent"] == "logistics" and r["status"] == "completed"
    assert "TRKUS88291034" in r["answer"]
    assert "context:order:ORD-1001" in r["context_used"]
    # return request without typing the order id -> approval -> ticket
    r2 = client.post("/chat", json={
        "message": "请帮我退货", "thread_id": "ctx-return",
        "page_context": {"page_type": "order", "order_id": "ORD-1002",
                         "locale": "zh"}}).json()
    assert r2["status"] == "pending_approval"
    assert r2["pending_action"]["order_id"] == "ORD-1002"
    r3 = client.post("/chat/resume",
                     json={"thread_id": "ctx-return", "approved": True}).json()
    assert r3["status"] == "completed" and r3["ticket_id"]
    tickets = client.get("/api/aftersales").json()["tickets"]
    assert any(t["ticket_id"] == r3["ticket_id"] for t in tickets)


def test_order_context_ownership_denial(client):
    login(client)  # demo user; ORD-2001 belongs to another customer
    r = client.post("/chat", json={
        "message": "track my order", "thread_id": "ctx-denied",
        "page_context": {"page_type": "order", "order_id": "ORD-2001",
                         "locale": "en"}}).json()
    assert r["status"] == "denied"
    assert "context:order:denied" in r["context_used"]
    assert "TRKGB55341098" not in r["answer"]  # no tracking leak
    assert "KUB-001" not in r["answer"]


def test_cart_context_chat(client):
    r = client.post("/chat", json={
        "message": "运费怎么算？怎么免邮？", "thread_id": "ctx-cart",
        "page_context": {"page_type": "cart", "locale": "zh",
                         "cart": {"items": [
                             {"variant_id": "KUB-001-STD", "qty": 2}]}}}).json()
    assert "context:cart" in r["context_used"]
    assert "49.98" in r["answer"] and "WELCOME10" in r["answer"]


def test_admin_ticket_approve_and_role_gate(client):
    login(client)
    ticket = client.post("/api/orders/ORD-1002/aftersales", json={
        "type": "return", "reason": "arrived damaged"}).json()["ticket"]
    assert ticket["status"] == "open"
    # customer cannot use admin APIs
    assert client.get("/api/admin/tickets").status_code == 403
    assert client.post(
        f"/api/admin/tickets/{ticket['ticket_id']}/approve",
        json={}).status_code == 403
    client.post("/api/auth/logout")
    login(client, "admin@kubays.example", "admin1234")
    dash = client.get("/api/admin/dashboard").json()
    assert dash["open_tickets"] >= 1 and dash["products"] >= 6
    decided = client.post(
        f"/api/admin/tickets/{ticket['ticket_id']}/approve",
        json={"note": "refund approved"}).json()["ticket"]
    assert decided["status"] == "refunded"
    assert decided["refund_amount_usd"] == 49.98
    # customer sees the progress update
    client.post("/api/auth/logout")
    login(client)
    mine = client.get("/api/aftersales").json()["tickets"]
    assert any(t["ticket_id"] == ticket["ticket_id"]
               and t["status"] == "refunded" for t in mine)


def test_admin_product_and_order_logistics(client):
    login(client, "admin@kubays.example", "admin1234")
    created = client.post("/api/admin/products", json={
        "name_zh": "测试新品", "name_en": "Test Gadget", "price_usd": 19.99,
        "stock": 25, "category": "odor-care"}).json()
    assert created["sku"].startswith("SKU-") and created["stock"] == 25
    updated = client.patch("/api/admin/orders/ORD-1003/status",
                           json={"status": "shipped",
                                 "location": "Shenzhen"}).json()
    assert updated["status"] == "shipped"
    assert updated["logistics"]["tracking_no"].startswith("TRK")
    event = client.post("/api/admin/orders/ORD-1003/logistics/events", json={
        "status": "in_transit", "location": "Singapore hub",
        "note_zh": "到达新加坡分拨中心", "note_en": "Arrived Singapore hub"}).json()
    assert event["events"][-1]["location"] == "Singapore hub"


def test_handoff_queue(client):
    r = client.post("/chat", json={"message": "转人工客服",
                                   "thread_id": "handoff-1"}).json()
    assert r["status"] == "escalated"
    login(client, "admin@kubays.example", "admin1234")
    handoffs = client.get("/api/admin/handoffs").json()["handoffs"]
    assert len(handoffs) == 1 and handoffs[0]["status"] == "open"
    handled = client.post(
        f"/api/admin/handoffs/{handoffs[0]['handoff_id']}/handle",
        json={"note": "called customer"}).json()["handoff"]
    assert handled["status"] == "handled"


def test_demo_seed_orders_and_storefront_shell(client):
    login(client)
    orders = client.get("/api/orders").json()["orders"]
    ids = {o["order_id"] for o in orders}
    assert {"ORD-1001", "ORD-1002", "ORD-1003", "ORD-1004"} <= ids
    detail = client.get("/api/orders/ORD-1001").json()
    assert detail["events"] and detail["logistics"]["eta"] == "2026-12-29"
    home = client.get("/")
    assert home.status_code == 200
    assert "KUBAY" in home.text and "跨境电商多智能体客服" in home.text
    assert "aiPanel" in home.text  # embedded assistant widget on the shell
