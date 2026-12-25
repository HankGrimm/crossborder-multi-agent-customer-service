"""Offline evaluation: intent accuracy, Recall@5, task completion.

Usage:  python -m eval.run_eval
Uses a throwaway in-memory DB; approval cases are auto-approved to measure
the full interrupt/resume flow.  Numbers printed are the real measured
results on eval/dataset.json (52 labelled zh/en cases).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.graph import SupportService  # noqa: E402
from app.intent import classify_intent, detect_language  # noqa: E402


def main() -> dict:
    dataset = json.loads((Path(__file__).parent / "dataset.json").read_text("utf-8"))
    service = SupportService(db_path=":memory:")

    intent_ok = 0
    recall_hits = recall_total = 0
    task_ok = 0
    failures = []

    for case in dataset:
        intent, _conf, _scores = classify_intent(case["message"])
        if intent == case["expected_intent"]:
            intent_ok += 1
        else:
            failures.append(f"{case['id']} intent {intent}!={case['expected_intent']}: {case['message']}")

        if case.get("expected_kb_slug"):
            recall_total += 1
            results = service.retriever.search(
                case["message"], language=detect_language(case["message"]), top_k=5)
            if any(r["slug"] == case["expected_kb_slug"] for r in results):
                recall_hits += 1
            else:
                failures.append(f"{case['id']} recall miss {case['expected_kb_slug']}: "
                                f"{[r['slug'] for r in results]}")

        result = service.chat(case["message"], case["user_id"], f"eval-{case['id']}")
        if result["status"] == "pending_approval":
            result = service.resume(f"eval-{case['id']}", approved=True)
        if result["status"] == case["expected_status"] and result["answer"]:
            task_ok += 1
        else:
            failures.append(f"{case['id']} status {result['status']}!="
                            f"{case['expected_status']}: {case['message']}")

    n = len(dataset)
    metrics = {
        "cases": n,
        "intent_accuracy": round(intent_ok / n, 4),
        "recall_at_5": round(recall_hits / recall_total, 4) if recall_total else None,
        "recall_cases": recall_total,
        "task_completion": round(task_ok / n, 4),
    }
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    if failures:
        print("\nFailures:")
        for f in failures:
            print(" -", f)
    return metrics


if __name__ == "__main__":
    main()
