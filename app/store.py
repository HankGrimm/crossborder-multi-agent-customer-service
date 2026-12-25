"""Storefront service layer (KUBAY'S DTC shop).

Shares the same SQLite DB and business tables as the LangGraph support
agent (see ``app/db.py``): checkout writes orders/order_items/logistics
rows that the agent's tools immediately read, and agent-created tickets
are the same rows the shop's after-sales page and admin console manage.

Money: USD is the base currency.  Display/transaction conversion uses
fixed demo rates; every order snapshots its transaction currency, FX rate
and converted total.  Payment is a mock (success/failure/cancel).
Checkout requires login (guest browsing + guest cart are supported and
the guest cart merges into the account cart on login).
"""
from __future__ import annotations

import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from .db import BusinessDB, hash_password, verify_password

# fixed demo FX rates (USD base); documented as a limitation in README
FX_RATES = {"USD": 1.0, "CNY": 7.20, "EUR": 0.92}
CURRENCY_SYMBOLS = {"USD": "$", "CNY": "¥", "EUR": "€"}
FREE_SHIPPING_THRESHOLD_USD = 100.0

SHIPPING_METHODS = {
    "standard": {"fee_usd": 6.99, "days_zh": "7-12 个工作日",
                 "days_en": "7-12 business days", "eta_days": 11},
    "ddp": {"fee_usd": 9.99, "days_zh": "6-10 个工作日（含税专线）",
            "days_en": "6-10 business days (DDP, taxes included)",
            "eta_days": 9},
    "express": {"fee_usd": 14.99, "days_zh": "3-5 个工作日",
                "days_en": "3-5 business days", "eta_days": 5},
}

COUNTRIES = ["US", "DE", "FR", "GB", "SG", "JP", "AU", "CA", "CN", "NL"]


def convert(amount_usd: float, currency: str) -> float:
    return round(amount_usd * FX_RATES.get(currency, 1.0), 2)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


class StoreError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


class StoreService:
    def __init__(self, db: BusinessDB):
        self.db = db

    # -- catalogue ---------------------------------------------------------
    def meta(self) -> dict:
        return {
            "brand": "KUBAY'S",
            "categories": self.db.execute(
                "SELECT * FROM categories ORDER BY slug"),
            "currencies": [{"code": c, "symbol": CURRENCY_SYMBOLS[c],
                            "rate_from_usd": r} for c, r in FX_RATES.items()],
            "shipping_methods": [
                {"code": code, **m} for code, m in SHIPPING_METHODS.items()],
            "free_shipping_threshold_usd": FREE_SHIPPING_THRESHOLD_USD,
            "countries": COUNTRIES,
            "coupons": self.db.execute(
                "SELECT code,kind,value,min_subtotal_usd,description_zh,"
                "description_en FROM coupons WHERE active=1 ORDER BY code"),
        }

    def _product_view(self, p: dict, currency: str = "USD") -> dict:
        variants = []
        for v in self.db.get_variants(p["sku"]):
            price = round(p["price_usd"] + (v["price_delta_usd"] or 0), 2)
            variants.append({**v, "price_usd": price,
                             "price": convert(price, currency),
                             "currency": currency})
        stock = sum(v["stock"] for v in variants) if variants else p["stock"]
        return {
            **p, "stock": stock, "variants": variants,
            "price": convert(p["price_usd"], currency),
            "compare_price": convert(p["compare_price_usd"], currency)
            if p.get("compare_price_usd") else None,
            "currency": currency,
        }

    def list_products(self, category: str | None = None, q: str | None = None,
                      sort: str = "featured", page: int = 1,
                      page_size: int = 12, currency: str = "USD") -> dict:
        products = [p for p in self.db.list_products(active_only=True)]
        if category:
            products = [p for p in products if p["category"] == category]
        if q:
            needle = q.strip().lower()
            products = [p for p in products if needle in (
                p["name_zh"] + p["name_en"] + (p["description_zh"] or "")
                + (p["description_en"] or "") + p["category"]).lower()]
        if sort == "price_asc":
            products.sort(key=lambda p: p["price_usd"])
        elif sort == "price_desc":
            products.sort(key=lambda p: -p["price_usd"])
        elif sort == "rating":
            products.sort(key=lambda p: -(p["rating"] or 0))
        elif sort == "newest":
            products.sort(key=lambda p: p["sku"], reverse=True)
        else:  # featured: badges + rating first
            products.sort(key=lambda p: (0 if p.get("badge") else 1,
                                         -(p["rating"] or 0)))
        total = len(products)
        start = max(page - 1, 0) * page_size
        items = [self._product_view(p, currency)
                 for p in products[start:start + page_size]]
        return {"items": items, "total": total, "page": page,
                "page_size": page_size,
                "pages": max(1, (total + page_size - 1) // page_size)}

    def get_product(self, sku: str, currency: str = "USD") -> dict | None:
        p = self.db.get_product(sku)
        if not p or not p.get("active", 1):
            return None
        return self._product_view(p, currency)

    # -- auth ----------------------------------------------------------------
    def register(self, email: str, password: str, name: str = "") -> dict:
        email = email.strip().lower()
        if "@" not in email or len(password) < 6:
            raise StoreError("invalid_input",
                             "valid email and password >= 6 chars required")
        if self.db.one("SELECT user_id FROM users WHERE email=?", (email,)):
            raise StoreError("email_taken", "email already registered")
        user_id = "user-" + uuid.uuid4().hex[:8]
        self.db.execute(
            "INSERT INTO users VALUES (?,?,?,?,?,?)",
            (user_id, email, hash_password(password), name or email.split("@")[0],
             "customer", _now()))
        return self._public_user(self._user(user_id))

    def login(self, email: str, password: str) -> tuple[dict, str]:
        row = self.db.one("SELECT * FROM users WHERE email=?",
                          (email.strip().lower(),))
        if not row or not verify_password(password, row["password_hash"]):
            raise StoreError("bad_credentials", "email or password incorrect")
        token = secrets.token_urlsafe(32)
        expires = (datetime.now(timezone.utc) + timedelta(days=14)).isoformat()
        self.db.execute("INSERT INTO sessions VALUES (?,?,?)",
                        (token, row["user_id"], expires))
        return self._public_user(row), token

    def logout(self, token: str | None) -> None:
        if token:
            self.db.execute("DELETE FROM sessions WHERE token=?", (token,))

    def user_for_token(self, token: str | None) -> dict | None:
        if not token:
            return None
        row = self.db.one(
            "SELECT u.* FROM sessions s JOIN users u ON u.user_id=s.user_id "
            "WHERE s.token=? AND s.expires_at>?", (token, _now()))
        return self._public_user(row) if row else None

    def _user(self, user_id: str) -> dict:
        return self.db.one("SELECT * FROM users WHERE user_id=?", (user_id,))

    @staticmethod
    def _public_user(row: dict) -> dict:
        return {"user_id": row["user_id"], "email": row["email"],
                "name": row["name"], "role": row["role"]}

    # -- cart ------------------------------------------------------------------
    def _cart_id(self, user: dict | None, guest_token: str | None,
                 create: bool = True) -> tuple[str | None, str | None]:
        """Return (cart_id, guest_token_to_set)."""
        if user:
            row = self.db.one(
                "SELECT cart_id FROM carts WHERE user_id=? ORDER BY created_at",
                (user["user_id"],))
            if row:
                return row["cart_id"], None
            if not create:
                return None, None
            cart_id = "cart-" + uuid.uuid4().hex[:12]
            self.db.execute("INSERT INTO carts VALUES (?,?,?,?,?)",
                            (cart_id, user["user_id"], None, _now(), _now()))
            return cart_id, None
        if guest_token:
            row = self.db.one(
                "SELECT cart_id FROM carts WHERE guest_token=?", (guest_token,))
            if row:
                return row["cart_id"], None
        if not create:
            return None, None
        guest_token = secrets.token_urlsafe(24)
        cart_id = "cart-" + uuid.uuid4().hex[:12]
        self.db.execute("INSERT INTO carts VALUES (?,?,?,?,?)",
                        (cart_id, None, guest_token, _now(), _now()))
        return cart_id, guest_token

    def merge_guest_cart(self, user: dict, guest_token: str | None) -> None:
        if not guest_token:
            return
        guest = self.db.one("SELECT cart_id FROM carts WHERE guest_token=?",
                            (guest_token,))
        if not guest:
            return
        cart_id, _ = self._cart_id(user, None)
        for item in self.db.execute(
                "SELECT * FROM cart_items WHERE cart_id=?", (guest["cart_id"],)):
            self._set_cart_item(cart_id, item["variant_id"], item["qty"],
                                add=True)
        self.db.execute("DELETE FROM cart_items WHERE cart_id=?",
                        (guest["cart_id"],))
        self.db.execute("DELETE FROM carts WHERE cart_id=?", (guest["cart_id"],))

    def _set_cart_item(self, cart_id: str, variant_id: str, qty: int,
                       add: bool = False) -> None:
        variant = self.db.get_variant(variant_id)
        if not variant or not variant.get("active", 1):
            raise StoreError("variant_not_found", variant_id)
        existing = self.db.one(
            "SELECT qty FROM cart_items WHERE cart_id=? AND variant_id=?",
            (cart_id, variant_id))
        new_qty = (existing["qty"] + qty) if (add and existing) else qty
        if new_qty <= 0:
            self.db.execute(
                "DELETE FROM cart_items WHERE cart_id=? AND variant_id=?",
                (cart_id, variant_id))
            return
        if new_qty > variant["stock"]:
            raise StoreError(
                "insufficient_stock",
                f"only {variant['stock']} left for {variant_id}")
        self.db.execute(
            "INSERT INTO cart_items VALUES (?,?,?) "
            "ON CONFLICT(cart_id,variant_id) DO UPDATE SET qty=excluded.qty",
            (cart_id, variant_id, new_qty))

    def cart_view(self, user: dict | None, guest_token: str | None,
                  currency: str = "USD") -> tuple[dict, str | None]:
        cart_id, set_token = self._cart_id(user, guest_token)
        items, subtotal = [], 0.0
        for row in self.db.execute(
                "SELECT * FROM cart_items WHERE cart_id=? ORDER BY variant_id",
                (cart_id,)):
            v = self.db.get_variant(row["variant_id"])
            if not v:
                continue
            unit = round(v["base_price_usd"] + (v["price_delta_usd"] or 0), 2)
            line = round(unit * row["qty"], 2)
            subtotal += line
            items.append({
                "variant_id": v["variant_id"], "sku": v["sku"],
                "name_zh": v["name_zh"], "name_en": v["name_en"],
                "label_zh": v["label_zh"], "label_en": v["label_en"],
                "icon": v["icon"], "hue": v["hue"], "stock": v["stock"],
                "qty": row["qty"], "unit_price_usd": unit,
                "unit_price": convert(unit, currency),
                "line_total_usd": line,
                "line_total": convert(line, currency),
            })
        subtotal = round(subtotal, 2)
        view = {
            "cart_id": cart_id, "items": items,
            "count": sum(i["qty"] for i in items),
            "subtotal_usd": subtotal,
            "subtotal": convert(subtotal, currency), "currency": currency,
            "free_shipping_threshold_usd": FREE_SHIPPING_THRESHOLD_USD,
            "free_shipping_remaining_usd": round(
                max(0.0, FREE_SHIPPING_THRESHOLD_USD - subtotal), 2),
        }
        return view, set_token

    def add_cart_item(self, user, guest_token, variant_id, qty=1):
        cart_id, set_token = self._cart_id(user, guest_token)
        self._set_cart_item(cart_id, variant_id, qty, add=True)
        view, _ = self.cart_view(user, guest_token or set_token)
        return view, set_token

    def update_cart_item(self, user, guest_token, variant_id, qty):
        cart_id, set_token = self._cart_id(user, guest_token)
        self._set_cart_item(cart_id, variant_id, qty, add=False)
        view, _ = self.cart_view(user, guest_token or set_token)
        return view, set_token

    # -- pricing / checkout ----------------------------------------------------
    def quote(self, user, guest_token, shipping_method="standard",
              coupon_code: str | None = None, currency="USD",
              country="US") -> dict:
        cart, _ = self.cart_view(user, guest_token, currency)
        return self._price(cart["subtotal_usd"], shipping_method,
                           coupon_code, currency, country,
                           item_count=cart["count"])

    def _price(self, subtotal: float, shipping_method: str,
               coupon_code: str | None, currency: str, country: str,
               item_count: int = 1) -> dict:
        method = SHIPPING_METHODS.get(shipping_method)
        if not method:
            raise StoreError("bad_shipping_method", shipping_method)
        discount, coupon, free_ship_coupon = 0.0, None, False
        if coupon_code:
            coupon = self.db.one(
                "SELECT * FROM coupons WHERE code=? AND active=1",
                (coupon_code.strip().upper(),))
            if not coupon:
                raise StoreError("coupon_invalid", coupon_code)
            if subtotal < (coupon["min_subtotal_usd"] or 0):
                raise StoreError(
                    "coupon_threshold",
                    f"{coupon['code']} requires subtotal >= "
                    f"${coupon['min_subtotal_usd']:.2f}")
            if coupon["kind"] == "percent":
                discount = round(subtotal * coupon["value"] / 100.0, 2)
            elif coupon["kind"] == "free_shipping":
                free_ship_coupon = True
        shipping = method["fee_usd"] if item_count else 0.0
        if shipping_method == "standard" and \
                subtotal - discount >= FREE_SHIPPING_THRESHOLD_USD:
            shipping = 0.0
        if free_ship_coupon:
            shipping = 0.0
        total = round(subtotal - discount + shipping, 2)
        return {
            "subtotal_usd": round(subtotal, 2), "discount_usd": discount,
            "shipping_usd": shipping, "total_usd": total,
            "coupon_code": coupon["code"] if coupon else None,
            "shipping_method": shipping_method, "country": country,
            "currency": currency, "fx_rate": FX_RATES.get(currency, 1.0),
            "subtotal": convert(subtotal, currency),
            "discount": convert(discount, currency),
            "shipping": convert(shipping, currency),
            "total": convert(total, currency),
            "eta_days": method["eta_days"],
        }

    def checkout(self, user: dict, guest_token: str | None, address: dict,
                 shipping_method="standard", coupon_code=None,
                 currency="USD", country="US") -> dict:
        cart, _ = self.cart_view(user, guest_token, currency)
        if not cart["items"]:
            raise StoreError("cart_empty", "cart is empty")
        for item in cart["items"]:  # re-validate stock server-side
            v = self.db.get_variant(item["variant_id"])
            if not v or item["qty"] > v["stock"]:
                raise StoreError("insufficient_stock", item["variant_id"])
        price = self._price(cart["subtotal_usd"], shipping_method,
                            coupon_code, currency, country,
                            item_count=cart["count"])
        order_id = self.db.next_id("orders", "order_id", "ORD-", 3001)
        items_text = ", ".join(f"{i['sku']} x{i['qty']}" for i in cart["items"])
        self.db.execute(
            "INSERT INTO orders (order_id,user_id,status,total_usd,currency,"
            "country,created_at,items,subtotal_usd,discount_usd,shipping_usd,"
            "coupon_code,shipping_method,address_json,payment_status,"
            "total_amount,fx_rate) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (order_id, user["user_id"], "pending_payment", price["total_usd"],
             currency, country, _today(), items_text, price["subtotal_usd"],
             price["discount_usd"], price["shipping_usd"],
             price["coupon_code"], shipping_method,
             json.dumps(address, ensure_ascii=False), "unpaid",
             price["total"], price["fx_rate"]))
        for i in cart["items"]:
            self.db.execute(
                "INSERT INTO order_items (order_id,sku,variant_id,name_zh,"
                "name_en,variant_label_zh,variant_label_en,unit_price_usd,"
                "qty,currency) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (order_id, i["sku"], i["variant_id"], i["name_zh"],
                 i["name_en"], i["label_zh"], i["label_en"],
                 i["unit_price_usd"], i["qty"], currency))
        cart_id, _ = self._cart_id(user, guest_token)
        self.db.execute("DELETE FROM cart_items WHERE cart_id=?", (cart_id,))
        return self.order_detail(order_id, user)

    def pay(self, order_id: str, user: dict, outcome: str) -> dict:
        check = self.db.get_order(order_id, user["user_id"])
        if not check["ok"]:
            raise StoreError(check["error"], order_id)
        order = check["order"]
        if order["payment_status"] == "paid":
            return self.order_detail(order_id, user)
        if outcome not in ("success", "failure", "cancel"):
            raise StoreError("bad_outcome", outcome)
        payment_id = "PAY-" + uuid.uuid4().hex[:10].upper()
        status = {"success": "succeeded", "failure": "failed",
                  "cancel": "cancelled"}[outcome]
        self.db.execute(
            "INSERT INTO payments VALUES (?,?,?,?,?,?,?,?,?)",
            (payment_id, order_id, "payment", "mock_card", status,
             order["total_usd"], order["currency"], order["total_amount"],
             _now()))
        if outcome != "success":
            self.db.execute(
                "UPDATE orders SET payment_status=? WHERE order_id=?",
                (status, order_id))
            return self.order_detail(order_id, user)
        # success: decrement stock, start fulfilment + logistics timeline
        for item in self.db.execute(
                "SELECT * FROM order_items WHERE order_id=?", (order_id,)):
            self.db.execute(
                "UPDATE product_variants SET stock=stock-? WHERE variant_id=?",
                (item["qty"], item["variant_id"]))
            self._sync_product_stock(item["sku"])
        eta = (datetime.now(timezone.utc).date() + timedelta(
            days=SHIPPING_METHODS.get(
                order["shipping_method"] or "standard", {}).get("eta_days", 11))
        ).isoformat()
        self.db.execute(
            "UPDATE orders SET status='processing', payment_status='paid' "
            "WHERE order_id=?", (order_id,))
        self.db.execute(
            "INSERT OR REPLACE INTO logistics VALUES (?,?,?,?,?,?,?)",
            (order_id, "", "", "preparing", "Shenzhen warehouse", eta,
             _today()))
        self._add_event(order_id, "preparing", "Shenzhen warehouse",
                        "支付成功，仓库正在打包",
                        "Payment confirmed; packing at warehouse")
        return self.order_detail(order_id, user)

    def _sync_product_stock(self, sku: str) -> None:
        row = self.db.one(
            "SELECT COALESCE(SUM(stock),0) AS s FROM product_variants "
            "WHERE sku=?", (sku,))
        self.db.execute("UPDATE products SET stock=? WHERE sku=?",
                        (row["s"], sku))

    def _add_event(self, order_id, status, location, note_zh, note_en):
        self.db.execute(
            "INSERT INTO logistics_events (order_id,status,location,note_zh,"
            "note_en,created_at) VALUES (?,?,?,?,?,?)",
            (order_id, status, location, note_zh, note_en, _today()))

    # -- orders / after-sales ----------------------------------------------------
    def list_orders(self, user: dict) -> list[dict]:
        rows = self.db.execute(
            "SELECT * FROM orders WHERE user_id=? ORDER BY created_at DESC, "
            "order_id DESC", (user["user_id"],))
        return [self._order_view(o) for o in rows]

    def _order_view(self, order: dict) -> dict:
        items = self.db.execute(
            "SELECT * FROM order_items WHERE order_id=? ORDER BY id",
            (order["order_id"],))
        for i in items:
            p = self.db.get_product(i["sku"]) or {}
            i["icon"], i["hue"] = p.get("icon"), p.get("hue")
        logistics = self.db.one(
            "SELECT * FROM logistics WHERE order_id=?", (order["order_id"],))
        return {**order, "items_detail": items, "logistics": logistics,
                "address": json.loads(order["address_json"])
                if order.get("address_json") else None}

    def order_detail(self, order_id: str, user: dict) -> dict:
        check = self.db.get_order(order_id, user["user_id"])
        if not check["ok"]:
            raise StoreError(check["error"], order_id)
        view = self._order_view(check["order"])
        view["events"] = self.db.execute(
            "SELECT * FROM logistics_events WHERE order_id=? ORDER BY id",
            (order_id,))
        view["tickets"] = self.db.execute(
            "SELECT * FROM tickets WHERE order_id=? ORDER BY created_at",
            (order_id,))
        view["payments"] = self.db.execute(
            "SELECT * FROM payments WHERE order_id=? ORDER BY created_at",
            (order_id,))
        return view

    def request_aftersales(self, user: dict, order_id: str, ticket_type: str,
                           reason: str) -> dict:
        if ticket_type not in ("refund", "return", "exchange", "aftersales"):
            raise StoreError("bad_type", ticket_type)
        result = self.db.create_ticket(
            user["user_id"], order_id, ticket_type, reason,
            idempotency_key="store-" + uuid.uuid4().hex)
        if not result["ok"]:
            raise StoreError(result["error"], order_id)
        return result["ticket"]

    def my_tickets(self, user: dict) -> list[dict]:
        return self.db.list_tickets(user["user_id"])

    # -- admin ---------------------------------------------------------------------
    @staticmethod
    def require_admin(user: dict | None) -> dict:
        if not user:
            raise StoreError("unauthorized", "login required")
        if user["role"] != "admin":
            raise StoreError("forbidden", "admin role required")
        return user

    def admin_dashboard(self) -> dict:
        def count(sql, params=()):
            return self.db.one(sql, params)["c"]
        sales = self.db.one(
            "SELECT COALESCE(SUM(total_usd),0) AS s FROM orders "
            "WHERE payment_status='paid'")["s"]
        return {
            "products": count("SELECT COUNT(*) c FROM products"),
            "orders": count("SELECT COUNT(*) c FROM orders"),
            "sales_usd": round(sales, 2),
            "open_tickets": count(
                "SELECT COUNT(*) c FROM tickets WHERE status='open'"),
            "open_handoffs": count(
                "SELECT COUNT(*) c FROM handoffs WHERE status='open'"),
            "users": count("SELECT COUNT(*) c FROM users"),
        }

    def admin_upsert_product(self, data: dict) -> dict:
        sku = (data.get("sku") or "").strip().upper()
        if not sku:
            sku = self.db.next_id("products", "sku", "SKU-", 2001)
        existing = self.db.get_product(sku)
        fields = {
            "name_zh": data.get("name_zh") or (existing or {}).get("name_zh", sku),
            "name_en": data.get("name_en") or (existing or {}).get("name_en", sku),
            "price_usd": float(data.get("price_usd",
                                        (existing or {}).get("price_usd", 0))),
            "category": data.get("category")
            or (existing or {}).get("category", "audio"),
            "description_zh": data.get("description_zh")
            or (existing or {}).get("description_zh", ""),
            "description_en": data.get("description_en")
            or (existing or {}).get("description_en", ""),
            "active": int(data.get("active", (existing or {}).get("active", 1))),
        }
        if existing:
            self.db.execute(
                "UPDATE products SET name_zh=?,name_en=?,price_usd=?,"
                "category=?,description_zh=?,description_en=?,"
                "description=?,active=? WHERE sku=?",
                (fields["name_zh"], fields["name_en"], fields["price_usd"],
                 fields["category"], fields["description_zh"],
                 fields["description_en"], fields["description_en"],
                 fields["active"], sku))
        else:
            self.db.execute(
                "INSERT INTO products (sku,name_zh,name_en,price_usd,stock,"
                "category,description,rating,reviews,badge,icon,hue,"
                "description_zh,description_en,specs_zh,specs_en,active) "
                "VALUES (?,?,?,?,0,?,?,4.5,0,'','box',210,?,?,'','',?)",
                (sku, fields["name_zh"], fields["name_en"], fields["price_usd"],
                 fields["category"], fields["description_en"],
                 fields["description_zh"], fields["description_en"],
                 fields["active"]))
            self.db.execute(
                "INSERT INTO product_variants VALUES (?,?,?,?,?,?)",
                (sku + "-STD", sku, "标准版", "Standard", 0,
                 int(data.get("stock", 0))))
        if data.get("stock") is not None and existing:
            variants = self.db.get_variants(sku)
            if variants:
                self.db.execute(
                    "UPDATE product_variants SET stock=? WHERE variant_id=?",
                    (int(data["stock"]), variants[0]["variant_id"]))
                self._sync_product_stock(sku)
        return self._product_view(self.db.get_product(sku))

    def admin_orders(self) -> list[dict]:
        rows = self.db.execute(
            "SELECT o.*, u.email FROM orders o LEFT JOIN users u "
            "ON u.user_id=o.user_id ORDER BY o.created_at DESC, o.order_id DESC")
        return [self._order_view(o) | {"email": o.get("email")} for o in rows]

    def admin_set_order_status(self, order_id: str, status: str,
                               location: str = "", carrier: str = "") -> dict:
        order = self.db.one("SELECT * FROM orders WHERE order_id=?", (order_id,))
        if not order:
            raise StoreError("order_not_found", order_id)
        if status not in ("pending_payment", "processing", "shipped",
                          "in_transit", "customs", "out_for_delivery",
                          "delivered", "cancelled"):
            raise StoreError("bad_status", status)
        self.db.execute("UPDATE orders SET status=? WHERE order_id=?",
                        (status, order_id))
        logistics = self.db.one(
            "SELECT * FROM logistics WHERE order_id=?", (order_id,))
        if logistics is None:
            eta = (datetime.now(timezone.utc).date()
                   + timedelta(days=9)).isoformat()
            self.db.execute(
                "INSERT INTO logistics VALUES (?,?,?,?,?,?,?)",
                (order_id, "", carrier, status, location or "Shenzhen", eta,
                 _today()))
            logistics = self.db.one(
                "SELECT * FROM logistics WHERE order_id=?", (order_id,))
        tracking = logistics["tracking_no"]
        if status in ("shipped", "in_transit") and not tracking:
            tracking = "TRK" + (order["country"] or "XX") + \
                secrets.token_hex(4).upper()
        self.db.execute(
            "UPDATE logistics SET status=?, location=?, carrier=?, "
            "tracking_no=?, last_update=? WHERE order_id=?",
            (status, location or logistics["location"],
             carrier or logistics["carrier"] or "GlobalExpress", tracking,
             _today(), order_id))
        self._add_event(order_id, status, location or logistics["location"],
                        f"物流状态更新为 {status}",
                        f"Shipment status updated to {status}")
        owner = {"user_id": order["user_id"]}
        return self.order_detail(order_id, owner)

    def admin_add_logistics_event(self, order_id, status, location,
                                  note_zh, note_en) -> dict:
        order = self.db.one("SELECT * FROM orders WHERE order_id=?", (order_id,))
        if not order:
            raise StoreError("order_not_found", order_id)
        self._add_event(order_id, status, location, note_zh, note_en)
        self.db.execute(
            "UPDATE logistics SET status=?, location=?, last_update=? "
            "WHERE order_id=?", (status, location, _today(), order_id))
        return self.order_detail(order_id, {"user_id": order["user_id"]})

    def admin_tickets(self) -> list[dict]:
        return self.db.execute(
            "SELECT t.*, u.email FROM tickets t LEFT JOIN users u "
            "ON u.user_id=t.user_id ORDER BY t.created_at DESC")

    def admin_decide_ticket(self, ticket_id: str, approve: bool,
                            note: str = "") -> dict:
        ticket = self.db.one("SELECT * FROM tickets WHERE ticket_id=?",
                             (ticket_id,))
        if not ticket:
            raise StoreError("ticket_not_found", ticket_id)
        if ticket["status"] != "open":
            raise StoreError("ticket_closed", ticket["status"])
        refund = None
        status = "approved" if approve else "rejected"
        if approve and ticket["type"] in ("refund", "return") \
                and ticket["order_id"]:
            order = self.db.one("SELECT * FROM orders WHERE order_id=?",
                                (ticket["order_id"],))
            if order:
                refund = order["total_usd"]
                self.db.execute(
                    "INSERT INTO payments VALUES (?,?,?,?,?,?,?,?,?)",
                    ("PAY-" + uuid.uuid4().hex[:10].upper(),
                     ticket["order_id"], "refund", "mock_card", "succeeded",
                     refund, order["currency"], order["total_amount"],
                     _now()))
                status = "refunded"
        self.db.execute(
            "UPDATE tickets SET status=?, admin_note=?, "
            "refund_amount_usd=?, updated_at=? WHERE ticket_id=?",
            (status, note, refund, _now(), ticket_id))
        return self.db.one("SELECT * FROM tickets WHERE ticket_id=?",
                           (ticket_id,))

    def admin_handoffs(self) -> list[dict]:
        return self.db.execute(
            "SELECT * FROM handoffs ORDER BY created_at DESC")

    def admin_handle_handoff(self, handoff_id: str, note: str = "") -> dict:
        row = self.db.one("SELECT * FROM handoffs WHERE handoff_id=?",
                          (handoff_id,))
        if not row:
            raise StoreError("handoff_not_found", handoff_id)
        self.db.execute(
            "UPDATE handoffs SET status='handled', handled_at=?, "
            "admin_note=? WHERE handoff_id=?", (_now(), note, handoff_id))
        return self.db.one("SELECT * FROM handoffs WHERE handoff_id=?",
                           (handoff_id,))
