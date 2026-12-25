"""Shared typed state for the LangGraph workflow.

Every node reads/writes only the fields it owns; the checkpointer persists
the whole state per ``thread_id`` so multi-turn slot filling, clarification
retries and human-approval interrupts can resume across requests.
"""
from __future__ import annotations

from typing import Any, TypedDict


class SupportState(TypedDict, total=False):
    # input
    user_id: str
    message: str
    language: str  # "zh" | "en"
    thread_id: str
    # storefront page context, validated server-side by the supervisor
    # (product is public; order ownership is checked; frontend prices /
    # statuses are never trusted).  ``context`` holds the sanitised result.
    page_context: dict[str, Any]
    context: dict[str, Any]
    context_used: list[str]
    # supervisor output
    intent: str  # product | order | logistics | aftersales | human | unknown
    slots: dict[str, Any]
    agent: str  # specialist that handled (or will handle) the turn
    retry_count: int
    # specialist output
    answer: str
    citations: list[dict[str, Any]]
    confidence: float
    tool_result: dict[str, Any]
    status: str  # completed | clarification | pending_approval | escalated | denied | cancelled
    # human review
    pending_action: dict[str, Any]
    approved: bool
    ticket_id: str
    # observability
    trace: list[str]
