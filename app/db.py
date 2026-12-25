"""Shared business layer: one SQLite DB for storefront + support agent.

The storefront (``app/store.py``) and the LangGraph support agent read and
write the *same* tables through this layer, so an order placed in the shop
is immediately queryable by the AI assistant, and an AI-created return
ticket shows up in the admin console and the customer's after-sales page.

Read tools and write tools are separated.  Agent write tools are only
invoked after human approval (interrupt/resume), enforce ownership, and
ticket creation is idempotent via a unique idempotency key.
All data is fictional seed data for the thesis demo.  Schema creation is
migration-safe (CREATE IF NOT EXISTS + add-missing-columns + seed-if-empty)
so an existing demo DB keeps working; on Railway the filesystem is
ephemeral and the DB simply reseeds.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

from .catalog import CATEGORIES, PRODUCTS

_SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    slug TEXT PRIMARY KEY, name_zh TEXT, name_en TEXT,
    tagline_zh TEXT, tagline_en TEXT
);
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY, name_zh TEXT, name_en TEXT,
    price_usd REAL, stock INTEGER, category TEXT, description TEXT,
    compare_price_usd REAL, rating REAL, reviews INTEGER, badge TEXT,
    icon TEXT, hue INTEGER, description_zh TEXT, description_en TEXT,
    specs_zh TEXT, specs_en TEXT, active INTEGER DEFAULT 1, image TEXT
);
CREATE TABLE IF NOT EXISTS product_variants (
    variant_id TEXT PRIMARY KEY, sku TEXT NOT NULL,
    label_zh TEXT, label_en TEXT, price_delta_usd REAL DEFAULT 0,
    stock INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL, name TEXT, role TEXT DEFAULT 'customer',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires_at TEXT
);
CREATE TABLE IF NOT EXISTS carts (
    cart_id TEXT PRIMARY KEY, user_id TEXT, guest_token TEXT,
    created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS cart_items (
    cart_id TEXT NOT NULL, variant_id TEXT NOT NULL, qty INTEGER NOT NULL,
    PRIMARY KEY (cart_id, variant_id)
);
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, status TEXT NOT NULL,
    total_usd REAL, currency TEXT, country TEXT, created_at TEXT,
    items TEXT, subtotal_usd REAL, discount_usd REAL DEFAULT 0,
    shipping_usd REAL DEFAULT 0, coupon_code TEXT, shipping_method TEXT,
    address_json TEXT, payment_status TEXT DEFAULT 'paid',
    total_amount REAL, fx_rate REAL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL,
    sku TEXT, variant_id TEXT, name_zh TEXT, name_en TEXT,
    variant_label_zh TEXT, variant_label_en TEXT,
    unit_price_usd REAL, qty INTEGER, currency TEXT
);
CREATE TABLE IF NOT EXISTS payments (
    payment_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, kind TEXT,
    method TEXT, status TEXT, amount_usd REAL, currency TEXT,
    amount REAL, created_at TEXT
);
CREATE TABLE IF NOT EXISTS logistics (
    order_id TEXT PRIMARY KEY, tracking_no TEXT, carrier TEXT,
    status TEXT, location TEXT, eta TEXT, last_update TEXT
);
CREATE TABLE IF NOT EXISTS logistics_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL,
    status TEXT, location TEXT, note_zh TEXT, note_en TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS coupons (
    code TEXT PRIMARY KEY, kind TEXT, value REAL,
    min_subtotal_usd REAL DEFAULT 0, active INTEGER DEFAULT 1,
    description_zh TEXT, description_en TEXT
);
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, order_id TEXT,
    type TEXT NOT NULL, reason TEXT, status TEXT NOT NULL,
    idempotency_key TEXT UNIQUE NOT NULL, created_at TEXT,
    updated_at TEXT, admin_note TEXT, refund_amount_usd REAL
);
CREATE TABLE IF NOT EXISTS handoffs (
    handoff_id TEXT PRIMARY KEY, thread_id TEXT, user_id TEXT,
    intent TEXT, summary TEXT, status TEXT DEFAULT 'open',
    created_at TEXT, handled_at TEXT, admin_note TEXT,
    UNIQUE (thread_id, summary)
);
"""

# columns added after the first MVP release; applied to existing DBs
_MIGRATIONS = {
    "products": [("compare_price_usd", "REAL"), ("rating", "REAL"),
                 ("reviews", "INTEGER"), ("badge", "TEXT"), ("icon", "TEXT"),
                 ("hue", "INTEGER"), ("description_zh", "TEXT"),
                 ("description_en", "TEXT"), ("specs_zh", "TEXT"),
                 ("specs_en", "TEXT"), ("active", "INTEGER DEFAULT 1"),
                 ("image", "TEXT")],
    "orders": [("subtotal_usd", "REAL"), ("discount_usd", "REAL DEFAULT 0"),
               ("shipping_usd", "REAL DEFAULT 0"), ("coupon_code", "TEXT"),
               ("shipping_method", "TEXT"), ("address_json", "TEXT"),
               ("payment_status", "TEXT DEFAULT 'paid'"),
               ("total_amount", "REAL"), ("fx_rate", "REAL DEFAULT 1")],
    "tickets": [("updated_at", "TEXT"), ("admin_note", "TEXT"),
                ("refund_amount_usd", "REAL")],
}

_ORDERS = [
    ("ORD-1001", "user-1001", "shipped", 24.99, "USD", "US", "2026-12-18", "KUB-001 x1"),
    ("ORD-1002", "user-1001", "delivered", 49.98, "USD", "DE", "2026-12-02", "KUB-003 x1, KUB-002 x1"),
    ("ORD-1003", "user-1001", "processing", 19.99, "USD", "SG", "2026-12-23", "KUB-002 x1"),
    ("ORD-1004", "user-1001", "delivered", 9.99, "USD", "US", "2026-11-20", "KUB-005 x1"),
    ("ORD-2001", "user-2002", "shipped", 24.99, "USD", "GB", "2026-12-19", "KUB-001 x1"),
]

_LOGISTICS = [
    ("ORD-1001", "TRKUS88291034", "GlobalExpress", "in_transit", "Los Angeles hub", "2026-12-29", "2026-12-24"),
    ("ORD-1002", "TRKDE77120045", "EuroPost", "delivered", "Berlin", "2026-12-12", "2026-12-12"),
    ("ORD-1003", "", "", "preparing", "Shenzhen warehouse", "2027-01-03", "2026-12-24"),
    ("ORD-1004", "TRKUS66019872", "GlobalExpress", "delivered", "Seattle", "2026-11-30", "2026-11-30"),
    ("ORD-2001", "TRKGB55341098", "EuroPost", "customs", "London Heathrow customs", "2026-12-30", "2026-12-24"),
]

_LOGISTICS_EVENTS = [
    ("ORD-1001", "preparing", "Shenzhen warehouse", "仓库正在打包", "Packing at warehouse", "2026-12-18"),
    ("ORD-1001", "shipped", "Shenzhen", "已交承运商 GlobalExpress", "Handed to GlobalExpress", "2026-12-19"),
    ("ORD-1001", "in_transit", "Los Angeles hub", "到达洛杉矶分拨中心", "Arrived at Los Angeles hub", "2026-12-24"),
    ("ORD-1002", "shipped", "Shenzhen", "已交承运商 EuroPost", "Handed to EuroPost", "2026-12-03"),
    ("ORD-1002", "delivered", "Berlin", "已签收", "Delivered", "2026-12-12"),
    ("ORD-1003", "preparing", "Shenzhen warehouse", "仓库正在打包", "Packing at warehouse", "2026-12-24"),
    ("ORD-1004", "delivered", "Seattle", "已签收", "Delivered", "2026-11-30"),
    ("ORD-2001", "customs", "London Heathrow customs", "清关中", "In customs clearance", "2026-12-24"),
]

_COUPONS = [
    ("WELCOME10", "percent", 10, 50, 1, "满 $50 享 9 折", "10% off orders over $50"),
    ("FREESHIP", "free_shipping", 0, 50, 1, "满 $50 免运费", "Free shipping over $50"),
    ("STUDENT5", "percent", 5, 0, 1, "学生专享 95 折", "5% student discount"),
]

# demo accounts (documented in README; fictional demo only)
_DEMO_USERS = [
    ("user-1001", "demo@kubays.example", "demo1234", "Demo Customer", "customer"),
    ("user-2002", "other@kubays.example", "other1234", "Other Customer", "customer"),
    ("user-admin", "admin@kubays.example", "admin1234", "KUBAY'S Admin", "admin"),
]


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
    return f"pbkdf2${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _algo, salt, _digest = stored.split("$", 2)
    except (ValueError, AttributeError):
        return False
    return secrets.compare_digest(hash_password(password, salt), stored)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class BusinessDB:
    def __init__(self, path: str | None = None):
        self.path = path or os.environ.get("DB_PATH", "data/app.db")
        if self.path != ":memory:":
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init()

    # -- schema / seed ----------------------------------------------------
    def _init(self) -> None:
        with self._lock:
            self._conn.executescript(_SCHEMA)
            for table, columns in _MIGRATIONS.items():
                existing = {r[1] for r in
                            self._conn.execute(f"PRAGMA table_info({table})")}
                for name, decl in columns:
                    if name not in existing:
                        self._conn.execute(
                            f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
            self._seed()
            self._conn.commit()

    def _seed(self) -> None:
        c = self._conn
        if c.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
            c.executemany("INSERT INTO categories VALUES (?,?,?,?,?)", CATEGORIES)
        if c.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            for (sku, nzh, nen, price, compare, cat, rating, reviews, badge,
                 icon, hue, dzh, den, szh, sen, variants, image) in PRODUCTS:
                stock = sum(v[4] for v in variants)
                c.execute(
                    "INSERT INTO products (sku,name_zh,name_en,price_usd,stock,"
                    "category,description,compare_price_usd,rating,reviews,"
                    "badge,icon,hue,description_zh,description_en,specs_zh,"
                    "specs_en,active,image) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?)",
                    (sku, nzh, nen, price, stock, cat, sen, compare, rating,
                     reviews, badge, icon, hue, dzh, den, szh, sen, image))
                c.executemany(
                    "INSERT INTO product_variants VALUES (?,?,?,?,?,?)",
                    [(v[0], sku, v[1], v[2], v[3], v[4]) for v in variants])
        if c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            for uid, email, pw, name, role in _DEMO_USERS:
                c.execute("INSERT INTO users VALUES (?,?,?,?,?,?)",
                          (uid, email, hash_password(pw), name, role, _now()))
        if c.execute("SELECT COUNT(*) FROM coupons").fetchone()[0] == 0:
            c.executemany("INSERT INTO coupons VALUES (?,?,?,?,?,?,?)", _COUPONS)
        if c.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            c.executemany(
                "INSERT INTO orders (order_id,user_id,status,total_usd,currency,"
                "country,created_at,items,subtotal_usd,total_amount) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                [(o[0], o[1], o[2], o[3], o[4], o[5], o[6], o[7], o[3], o[3])
                 for o in _ORDERS])
            c.executemany("INSERT INTO logistics VALUES (?,?,?,?,?,?,?)", _LOGISTICS)
            c.executemany(
                "INSERT INTO logistics_events (order_id,status,location,"
                "note_zh,note_en,created_at) VALUES (?,?,?,?,?,?)",
                _LOGISTICS_EVENTS)
            self._seed_order_items()

    def _seed_order_items(self) -> None:
        c = self._conn
        if c.execute("SELECT COUNT(*) FROM order_items").fetchone()[0]:
            return
        prices = {p[0]: p for p in PRODUCTS}
        for oid, _uid, _st, _total, cur, _ct, _dt, items in _ORDERS:
            for part in items.split(","):
                sku, qty = part.strip().split(" x")
                p = prices.get(sku)
                if not p:
                    continue
                variant = p[15][0]
                c.execute(
                    "INSERT INTO order_items (order_id,sku,variant_id,name_zh,"
                    "name_en,variant_label_zh,variant_label_en,unit_price_usd,"
                    "qty,currency) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (oid, sku, variant[0], p[1], p[2], variant[1], variant[2],
                     p[3] + variant[3], int(qty), cur))

    # -- helpers ------------------------------------------------------------
    def execute(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            self._conn.commit()
            return [dict(r) for r in rows]

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.execute(sql, params)
        return rows[0] if rows else None

    def next_id(self, table: str, column: str, prefix: str, start: int) -> str:
        with self._lock:
            rows = self._conn.execute(
                f"SELECT {column} FROM {table}").fetchall()
        nums = []
        for (value,) in rows:
            tail = str(value).removeprefix(prefix)
            if tail.isdigit():
                nums.append(int(tail))
        return f"{prefix}{max([start - 1] + nums) + 1:04d}"

    # -- read tools (agent + store) -----------------------------------------
    def search_products(self, query: str) -> list[dict]:
        q = f"%{query.strip()}%"
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM products WHERE active=1 AND (name_zh LIKE ? "
                "OR name_en LIKE ? OR category LIKE ? OR description LIKE ?) "
                "ORDER BY sku", (q, q, q, q)).fetchall()
            if not rows:  # fall back to any product whose name shares a token
                rows = self._conn.execute(
                    "SELECT * FROM products WHERE active=1 ORDER BY sku").fetchall()
                toks = [t for t in query.lower().split() if len(t) > 2]
                rows = [r for r in rows
                        if any(t in (r["name_en"] + r["description"]).lower()
                               for t in toks)]
        return [dict(r) for r in rows]

    def list_products(self, active_only: bool = False) -> list[dict]:
        sql = "SELECT * FROM products"
        if active_only:
            sql += " WHERE active=1"
        sql += " ORDER BY sku"
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql)]

    def get_product(self, sku: str) -> dict | None:
        return self.one("SELECT * FROM products WHERE sku=?", (sku,))

    def get_variants(self, sku: str) -> list[dict]:
        return self.execute(
            "SELECT * FROM product_variants WHERE sku=? ORDER BY variant_id",
            (sku,))

    def get_variant(self, variant_id: str) -> dict | None:
        return self.one(
            "SELECT v.*, p.name_zh, p.name_en, p.price_usd AS base_price_usd, "
            "p.active, p.category, p.icon, p.hue FROM product_variants v "
            "JOIN products p ON p.sku=v.sku WHERE v.variant_id=?",
            (variant_id,))

    def get_order(self, order_id: str, user_id: str) -> dict:
        """Ownership-checked order lookup. Never leaks other users' orders."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        if row is None:
            return {"ok": False, "error": "order_not_found", "order_id": order_id}
        if row["user_id"] != user_id:
            return {"ok": False, "error": "ownership_mismatch", "order_id": order_id}
        return {"ok": True, "order": dict(row)}

    def get_logistics(self, order_id: str, user_id: str) -> dict:
        check = self.get_order(order_id, user_id)
        if not check["ok"]:
            return check
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM logistics WHERE order_id = ?", (order_id,)).fetchone()
        if row is None:
            return {"ok": False, "error": "logistics_not_found", "order_id": order_id}
        return {"ok": True, "order": check["order"], "logistics": dict(row)}

    # -- write tools (human approval required by graph design) --------------
    def create_ticket(self, user_id: str, order_id: str | None, ticket_type: str,
                      reason: str, idempotency_key: str) -> dict:
        if order_id:
            check = self.get_order(order_id, user_id)
            if not check["ok"]:
                return check
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM tickets WHERE idempotency_key = ?",
                (idempotency_key,)).fetchone()
            if existing:
                return {"ok": True, "ticket": dict(existing), "deduplicated": True}
            ticket_id = self._next_ticket_id_locked()
            now = _now()
            self._conn.execute(
                "INSERT INTO tickets (ticket_id,user_id,order_id,type,reason,"
                "status,idempotency_key,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (ticket_id, user_id, order_id, ticket_type, reason,
                 "open", idempotency_key, now, now))
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
        return {"ok": True, "ticket": dict(row), "deduplicated": False}

    def _next_ticket_id_locked(self) -> str:
        rows = self._conn.execute("SELECT ticket_id FROM tickets").fetchall()
        nums = [int(r[0].removeprefix("TCK-")) for r in rows
                if str(r[0]).removeprefix("TCK-").isdigit()]
        return f"TCK-{max([0] + nums) + 1:04d}"

    def list_tickets(self, user_id: str | None = None) -> list[dict]:
        if user_id:
            return self.execute(
                "SELECT * FROM tickets WHERE user_id=? "
                "ORDER BY created_at, ticket_id", (user_id,))
        return self.execute(
            "SELECT * FROM tickets ORDER BY created_at, ticket_id")

    def create_handoff(self, thread_id: str, user_id: str, intent: str,
                       summary: str) -> dict:
        """Record a human-agent handoff for the admin queue (idempotent)."""
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM handoffs WHERE thread_id=? AND summary=?",
                (thread_id, summary)).fetchone()
            if existing:
                return dict(existing)
            count = self._conn.execute(
                "SELECT COUNT(*) FROM handoffs").fetchone()[0]
            handoff_id = f"HND-{count + 1:04d}"
            self._conn.execute(
                "INSERT INTO handoffs (handoff_id,thread_id,user_id,intent,"
                "summary,status,created_at) VALUES (?,?,?,?,?,'open',?)",
                (handoff_id, thread_id, user_id, intent, summary, _now()))
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM handoffs WHERE handoff_id=?",
                (handoff_id,)).fetchone()
        return dict(row)
