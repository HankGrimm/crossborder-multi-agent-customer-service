"""FastAPI entry point: KUBAY'S storefront + LangGraph support agent.

One modular-monolith service (Railway free tier friendly):
  /                 storefront SPA (shop + embedded AI assistant widget)
  /api/...          store / auth / orders / admin APIs
  /chat             multi-agent customer service (page_context aware)
  /chat/resume      human-approval resume for write operations
  /health           health + LLM chain status

Run:  uvicorn app.main:app --reload --port 8000
No API key is required; see .env.example for the optional LLM hook.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .graph import SupportService
from .llm import llm_enabled, llm_status
from .store import StoreError

STATIC_DIR = Path(__file__).parent / "static"
SESSION_COOKIE = "nova_session"
CART_COOKIE = "nova_cart"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    user_id: str = "user-1001"
    thread_id: str | None = None
    page_context: dict[str, Any] | None = None


class ResumeRequest(BaseModel):
    thread_id: str
    approved: bool


class AuthRequest(BaseModel):
    email: str
    password: str
    name: str = ""


class CartItemRequest(BaseModel):
    variant_id: str
    qty: int = 1


class QuoteRequest(BaseModel):
    shipping_method: str = "standard"
    coupon_code: str | None = None
    currency: str = "USD"
    country: str = "US"


class CheckoutRequest(QuoteRequest):
    address: dict[str, Any] = {}


class PayRequest(BaseModel):
    outcome: str = "success"  # success | failure | cancel (mock payment)


class AftersalesRequest(BaseModel):
    type: str = "return"
    reason: str = ""


class AdminProductRequest(BaseModel):
    sku: str | None = None
    name_zh: str | None = None
    name_en: str | None = None
    price_usd: float | None = None
    category: str | None = None
    description_zh: str | None = None
    description_en: str | None = None
    stock: int | None = None
    active: int | None = None


class AdminOrderStatusRequest(BaseModel):
    status: str
    location: str = ""
    carrier: str = ""


class AdminEventRequest(BaseModel):
    status: str
    location: str = ""
    note_zh: str = ""
    note_en: str = ""


class AdminNoteRequest(BaseModel):
    note: str = ""


def create_app(db_path: str | None = None) -> FastAPI:
    service = SupportService(db_path=db_path)
    store = service.store
    app = FastAPI(
        title="KUBAY'S Pet Odor Care Store + Multi-Agent Customer Service",
        description="KUBAY'S DTC storefront with an embedded LangGraph supervisor + "
                    "specialist agents, hybrid RAG and human approval "
                    "before business writes. Thesis demo.",
        version="0.2.0",
    )
    app.state.service = service
    app.state.store = store

    @app.exception_handler(StoreError)
    def store_error(_request: Request, exc: StoreError) -> JSONResponse:
        status = {"unauthorized": 401, "bad_credentials": 401,
                  "forbidden": 403, "ownership_mismatch": 403,
                  "order_not_found": 404, "ticket_not_found": 404,
                  "handoff_not_found": 404, "variant_not_found": 404,
                  "email_taken": 409}.get(exc.code, 400)
        return JSONResponse(status_code=status,
                            content={"error": exc.code, "message": exc.message})

    def current_user(request: Request) -> dict | None:
        return store.user_for_token(request.cookies.get(SESSION_COOKIE))

    def require_user(request: Request) -> dict:
        user = current_user(request)
        if not user:
            raise StoreError("unauthorized", "login required")
        return user

    def guest_token(request: Request) -> str | None:
        return request.headers.get("x-cart-token") \
            or request.cookies.get(CART_COOKIE)

    def set_cart_cookie(response: Response, token: str | None) -> None:
        if token:
            response.set_cookie(CART_COOKIE, token, max_age=30 * 86400,
                                httponly=True, samesite="lax")

    # -- pages / health ------------------------------------------------------
    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/assets/{name}", include_in_schema=False)
    def asset(name: str) -> FileResponse:
        # owner product photos, web-optimised; basename only, no traversal
        safe = Path(name).name
        path = STATIC_DIR / "assets" / safe
        if not path.is_file():
            raise StoreError("variant_not_found", safe)
        media = {"glb": "model/gltf-binary", "jpg": "image/jpeg",
                 "png": "image/png", "webp": "image/webp"}.get(
                     path.suffix.lstrip(".").lower())
        return FileResponse(path, media_type=media, headers={
            "Cache-Control": "public, max-age=604800, immutable"})

    @app.get("/vendor/{path:path}", include_in_schema=False)
    def vendor(path: str) -> FileResponse:
        # self-hosted Three.js (MIT, see vendor/LICENSE-three.txt)
        base = (STATIC_DIR / "vendor").resolve()
        target = (base / path).resolve()
        if base not in target.parents or not target.is_file():
            raise StoreError("variant_not_found", path)
        media = {".js": "text/javascript", ".woff2": "font/woff2",
                 ".txt": "text/plain; charset=utf-8",
                 ".css": "text/css"}.get(target.suffix.lower(),
                                          "application/octet-stream")
        return FileResponse(target, media_type=media, headers={
            "Cache-Control": "public, max-age=604800, immutable"})

    @app.get("/health")
    @app.get("/api/status")
    def health() -> dict:
        return {
            "status": "ok",
            "brand": "KUBAY'S",
            "knowledge_entries": len(service.retriever.entries),
            "products": len(service.db.list_products(active_only=True)),
            "agents": ["supervisor", "product", "order", "logistics",
                       "aftersales", "human_review"],
            "llm_enabled": llm_enabled(),
            "llm": llm_status(),
        }

    # -- support agent ---------------------------------------------------------
    @app.post("/chat")
    def chat(req: ChatRequest, request: Request) -> dict:
        # a logged-in session wins over the body user_id; the body value is
        # kept for backward compatibility with existing clients/tests
        user = current_user(request)
        user_id = user["user_id"] if user else req.user_id
        thread_id = req.thread_id or uuid.uuid4().hex[:16]
        return service.chat(req.message, user_id, thread_id,
                            page_context=req.page_context)

    @app.post("/chat/resume")
    def chat_resume(req: ResumeRequest) -> dict:
        return service.resume(req.thread_id, req.approved)

    @app.get("/knowledge/search")
    def knowledge_search(q: str = Query(min_length=1),
                         lang: str | None = None,
                         k: int = Query(default=5, ge=1, le=20)) -> dict:
        results = service.retriever.search(q, language=lang, top_k=k)
        return {"query": q, "confidence": service.retriever.confidence(results),
                "results": results}

    # -- storefront --------------------------------------------------------------
    @app.get("/api/store/meta")
    def store_meta() -> dict:
        return store.meta()

    @app.get("/api/products")
    def products(category: str | None = None, q: str | None = None,
                 sort: str = "featured", page: int = Query(1, ge=1),
                 page_size: int = Query(12, ge=1, le=48),
                 currency: str = "USD") -> dict:
        return store.list_products(category, q, sort, page, page_size, currency)

    @app.get("/api/products/{sku}")
    def product_detail(sku: str, currency: str = "USD") -> dict:
        product = store.get_product(sku, currency)
        if not product:
            raise StoreError("variant_not_found", sku)
        return product

    # -- auth ----------------------------------------------------------------------
    @app.post("/api/auth/register")
    def register(req: AuthRequest, request: Request,
                 response: Response) -> dict:
        store.register(req.email, req.password, req.name)
        user, token = store.login(req.email, req.password)
        store.merge_guest_cart(user, guest_token(request))
        response.set_cookie(SESSION_COOKIE, token, max_age=14 * 86400,
                            httponly=True, samesite="lax")
        return {"user": user}

    @app.post("/api/auth/login")
    def login(req: AuthRequest, request: Request, response: Response) -> dict:
        user, token = store.login(req.email, req.password)
        store.merge_guest_cart(user, guest_token(request))
        response.set_cookie(SESSION_COOKIE, token, max_age=14 * 86400,
                            httponly=True, samesite="lax")
        return {"user": user}

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response) -> dict:
        store.logout(request.cookies.get(SESSION_COOKIE))
        response.delete_cookie(SESSION_COOKIE)
        return {"ok": True}

    @app.get("/api/auth/me")
    def me(request: Request) -> dict:
        return {"user": current_user(request)}

    # -- cart / checkout -------------------------------------------------------------
    @app.get("/api/cart")
    def cart(request: Request, response: Response,
             currency: str = "USD") -> dict:
        view, token = store.cart_view(current_user(request),
                                      guest_token(request), currency)
        set_cart_cookie(response, token)
        return view

    @app.post("/api/cart/items")
    def cart_add(req: CartItemRequest, request: Request,
                 response: Response) -> dict:
        view, token = store.add_cart_item(current_user(request),
                                          guest_token(request),
                                          req.variant_id, req.qty)
        set_cart_cookie(response, token)
        return view

    @app.patch("/api/cart/items/{variant_id}")
    def cart_update(variant_id: str, req: CartItemRequest, request: Request,
                    response: Response) -> dict:
        view, token = store.update_cart_item(current_user(request),
                                             guest_token(request),
                                             variant_id, req.qty)
        set_cart_cookie(response, token)
        return view

    @app.delete("/api/cart/items/{variant_id}")
    def cart_remove(variant_id: str, request: Request,
                    response: Response) -> dict:
        view, token = store.update_cart_item(current_user(request),
                                             guest_token(request),
                                             variant_id, 0)
        set_cart_cookie(response, token)
        return view

    @app.post("/api/checkout/quote")
    def checkout_quote(req: QuoteRequest, request: Request) -> dict:
        return store.quote(current_user(request), guest_token(request),
                           req.shipping_method, req.coupon_code,
                           req.currency, req.country)

    @app.post("/api/checkout")
    def checkout(req: CheckoutRequest, request: Request) -> dict:
        user = require_user(request)  # checkout requires login (documented)
        return store.checkout(user, guest_token(request), req.address,
                              req.shipping_method, req.coupon_code,
                              req.currency, req.country)

    @app.post("/api/orders/{order_id}/pay")
    def pay(order_id: str, req: PayRequest, request: Request) -> dict:
        return store.pay(order_id, require_user(request), req.outcome)

    # -- my orders / after-sales -------------------------------------------------------
    @app.get("/api/orders")
    def my_orders(request: Request) -> dict:
        return {"orders": store.list_orders(require_user(request))}

    @app.get("/api/orders/{order_id}")
    def my_order(order_id: str, request: Request) -> dict:
        return store.order_detail(order_id, require_user(request))

    @app.post("/api/orders/{order_id}/aftersales")
    def order_aftersales(order_id: str, req: AftersalesRequest,
                         request: Request) -> dict:
        ticket = store.request_aftersales(require_user(request), order_id,
                                          req.type, req.reason)
        return {"ticket": ticket}

    @app.get("/api/aftersales")
    def my_aftersales(request: Request) -> dict:
        return {"tickets": store.my_tickets(require_user(request))}

    # -- admin (role-gated) ---------------------------------------------------------------
    def admin(request: Request) -> dict:
        return store.require_admin(current_user(request))

    @app.get("/api/admin/dashboard")
    def admin_dashboard(request: Request) -> dict:
        admin(request)
        return store.admin_dashboard()

    @app.get("/api/admin/products")
    def admin_products(request: Request) -> dict:
        admin(request)
        return {"products": [store._product_view(p)
                             for p in service.db.list_products()]}

    @app.post("/api/admin/products")
    def admin_create_product(req: AdminProductRequest,
                             request: Request) -> dict:
        admin(request)
        return store.admin_upsert_product(req.model_dump(exclude_none=True))

    @app.patch("/api/admin/products/{sku}")
    def admin_update_product(sku: str, req: AdminProductRequest,
                             request: Request) -> dict:
        admin(request)
        data = req.model_dump(exclude_none=True)
        data["sku"] = sku
        return store.admin_upsert_product(data)

    @app.get("/api/admin/orders")
    def admin_orders(request: Request) -> dict:
        admin(request)
        return {"orders": store.admin_orders()}

    @app.patch("/api/admin/orders/{order_id}/status")
    def admin_order_status(order_id: str, req: AdminOrderStatusRequest,
                           request: Request) -> dict:
        admin(request)
        return store.admin_set_order_status(order_id, req.status,
                                            req.location, req.carrier)

    @app.post("/api/admin/orders/{order_id}/logistics/events")
    def admin_logistics_event(order_id: str, req: AdminEventRequest,
                              request: Request) -> dict:
        admin(request)
        return store.admin_add_logistics_event(
            order_id, req.status, req.location, req.note_zh, req.note_en)

    @app.get("/api/admin/tickets")
    def admin_tickets_api(request: Request) -> dict:
        admin(request)
        return {"tickets": store.admin_tickets()}

    @app.post("/api/admin/tickets/{ticket_id}/approve")
    def admin_ticket_approve(ticket_id: str, req: AdminNoteRequest,
                             request: Request) -> dict:
        admin(request)
        return {"ticket": store.admin_decide_ticket(ticket_id, True, req.note)}

    @app.post("/api/admin/tickets/{ticket_id}/reject")
    def admin_ticket_reject(ticket_id: str, req: AdminNoteRequest,
                            request: Request) -> dict:
        admin(request)
        return {"ticket": store.admin_decide_ticket(ticket_id, False, req.note)}

    @app.get("/api/admin/handoffs")
    def admin_handoffs(request: Request) -> dict:
        admin(request)
        return {"handoffs": store.admin_handoffs()}

    @app.post("/api/admin/handoffs/{handoff_id}/handle")
    def admin_handoff_handle(handoff_id: str, req: AdminNoteRequest,
                             request: Request) -> dict:
        admin(request)
        return {"handoff": store.admin_handle_handoff(handoff_id, req.note)}

    # -- legacy demo endpoints (kept for backward compatibility) --------------------
    @app.get("/admin/tickets")
    def legacy_admin_tickets() -> dict:
        return {"tickets": service.db.list_tickets()}

    @app.get("/admin/sessions")
    def legacy_admin_sessions() -> dict:
        return {"sessions": list(service.sessions.values())}

    @app.get("/admin/products")
    def legacy_admin_products() -> dict:
        return {"products": service.db.list_products()}

    return app


app = create_app()

if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
