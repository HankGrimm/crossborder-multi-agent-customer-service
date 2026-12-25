"""Mock business layer: SQLite seed data + tool functions.

Read tools and write tools are separated.  Write tools are only invoked by
the graph after human approval (interrupt/resume), enforce ownership, and
ticket creation is idempotent via a unique idempotency key.
All data is fictional seed data for the thesis demo.
"""
from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime, timezone

_SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY, name_zh TEXT, name_en TEXT,
    price_usd REAL, stock INTEGER, category TEXT, description TEXT
);
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, status TEXT NOT NULL,
    total_usd REAL, currency TEXT, country TEXT, created_at TEXT,
    items TEXT
);
CREATE TABLE IF NOT EXISTS logistics (
    order_id TEXT PRIMARY KEY, tracking_no TEXT, carrier TEXT,
    status TEXT, location TEXT, eta TEXT, last_update TEXT
);
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, order_id TEXT,
    type TEXT NOT NULL, reason TEXT, status TEXT NOT NULL,
    idempotency_key TEXT UNIQUE NOT NULL, created_at TEXT
);
"""

_PRODUCTS = [
    ("SKU-1001", "无线降噪耳机 Pro", "Wireless Noise-Cancelling Earbuds Pro", 59.99, 320, "audio", "Bluetooth 5.3, ANC, 30h battery, IPX5"),
    ("SKU-1002", "65W氮化镓充电器", "65W GaN Charger", 24.99, 850, "accessory", "USB-C PD fast charging, 100-240V"),
    ("SKU-1003", "智能手表 S2", "Smart Watch S2", 89.99, 150, "wearable", "Heart-rate, sleep tracking, 14-day battery"),
    ("SKU-1004", "便携蓝牙音箱", "Portable Bluetooth Speaker", 39.99, 0, "audio", "IPX7 waterproof, 20h playtime"),
    ("SKU-1005", "机械键盘 K87", "Mechanical Keyboard K87", 69.99, 210, "computer", "Hot-swappable switches, tri-mode connection"),
    ("SKU-1006", "人体工学鼠标", "Ergonomic Wireless Mouse", 29.99, 430, "computer", "Silent clicks, 4000 DPI"),
]

_ORDERS = [
    ("ORD-1001", "user-1001", "shipped", 59.99, "USD", "US", "2026-12-18", "SKU-1001 x1"),
    ("ORD-1002", "user-1001", "delivered", 94.98, "USD", "DE", "2026-12-02", "SKU-1005 x1, SKU-1002 x1"),
    ("ORD-1003", "user-1001", "processing", 89.99, "USD", "SG", "2026-12-23", "SKU-1003 x1"),
    ("ORD-1004", "user-1001", "delivered", 39.99, "USD", "US", "2026-11-20", "SKU-1004 x1"),
    ("ORD-2001", "user-2002", "shipped", 29.99, "USD", "GB", "2026-12-19", "SKU-1006 x1"),
]

_LOGISTICS = [
    ("ORD-1001", "TRKUS88291034", "GlobalExpress", "in_transit", "Los Angeles hub", "2026-12-29", "2026-12-24"),
    ("ORD-1002", "TRKDE77120045", "EuroPost", "delivered", "Berlin", "2026-12-12", "2026-12-12"),
    ("ORD-1003", "", "", "preparing", "Shenzhen warehouse", "2027-01-03", "2026-12-24"),
    ("ORD-1004", "TRKUS66019872", "GlobalExpress", "delivered", "Seattle", "2026-11-30", "2026-11-30"),
    ("ORD-2001", "TRKGB55341098", "EuroPost", "customs", "London Heathrow customs", "2026-12-30", "2026-12-24"),
]


class BusinessDB:
    def __init__(self, path: str | None = None):
        self.path = path or os.environ.get("DB_PATH", "data/app.db")
        if self.path != ":memory:":
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init()

    def _init(self) -> None:
        with self._lock:
            self._conn.executescript(_SCHEMA)
            if self._conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
                self._conn.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?)", _PRODUCTS)
                self._conn.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)", _ORDERS)
                self._conn.executemany("INSERT INTO logistics VALUES (?,?,?,?,?,?,?)", _LOGISTICS)
            self._conn.commit()

    # -- read tools ------------------------------------------------------
    def search_products(self, query: str) -> list[dict]:
        q = f"%{query.strip()}%"
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM products WHERE name_zh LIKE ? OR name_en LIKE ? "
                "OR category LIKE ? OR description LIKE ? ORDER BY sku",
                (q, q, q, q)).fetchall()
            if not rows:  # fall back to any product whose name shares a token
                rows = self._conn.execute("SELECT * FROM products ORDER BY sku").fetchall()
                toks = [t for t in query.lower().split() if len(t) > 2]
                rows = [r for r in rows
                        if any(t in (r["name_en"] + r["description"]).lower() for t in toks)]
        return [dict(r) for r in rows]

    def list_products(self) -> list[dict]:
        with self._lock:
            return [dict(r) for r in
                    self._conn.execute("SELECT * FROM products ORDER BY sku")]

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

    # -- write tools (human approval required by graph design) -----------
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
            count = self._conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
            ticket_id = f"TCK-{count + 1:04d}"
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self._conn.execute(
                "INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?)",
                (ticket_id, user_id, order_id, ticket_type, reason,
                 "open", idempotency_key, now))
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
        return {"ok": True, "ticket": dict(row), "deduplicated": False}

    def list_tickets(self) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(
                "SELECT * FROM tickets ORDER BY created_at, ticket_id")]
