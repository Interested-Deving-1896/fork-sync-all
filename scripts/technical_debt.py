#!/usr/bin/env python3
"""Validate and prioritize an explicit, evidence-backed technical-debt inventory.

This first implementation is intentionally offline: it does not scan source,
open issues, modify repositories, or apply remediation.
"""
from __future__ import annotations
import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = {"architecture", "maintainability", "testing", "security", "dependency",
              "documentation", "performance", "reliability", "accessibility",
              "operations", "portability", "duplication", "observability"}
STATUSES = {"identified", "accepted", "planned", "in_progress", "blocked", "deferred", "resolved"}
DIMENSIONS = ("impact", "urgency", "recurrence", "effort")

class InventoryError(ValueError):
    """Raised when an inventory is malformed or incomplete."""

def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())

def _date(value: Any, field: str, item_id: str) -> date:
    if not _nonempty(value):
        raise InventoryError(f"{item_id}: {field} must be an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise InventoryError(f"{item_id}: invalid {field}: {value}") from exc

def validate_inventory(data: Any, today: date | None = None) -> dict[str, Any]:
    """Validate the schema and return a stable, priority-sorted report."""
    today = today or date.today()
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise InventoryError("inventory must be an object with schema_version: 1")
    items = data.get("items")
    if not isinstance(items, list):
        raise InventoryError("items must be an array")
    seen: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise InventoryError(f"items[{index}] must be an object")
        item_id = item.get("id")
        if not _nonempty(item_id):
            raise InventoryError(f"items[{index}].id must be a non-empty string")
        if item_id in seen:
            raise InventoryError(f"duplicate technical-debt id: {item_id}")
        seen.add(item_id)
        for field in ("title", "description", "scope", "owner"):
            if not _nonempty(item.get(field)):
                raise InventoryError(f"{item_id}: {field} must be a non-empty string")
        if not isinstance(item.get("category"), str) or item["category"] not in CATEGORIES:
            raise InventoryError(f"{item_id}: unsupported category: {item.get('category')}")
        status = item.get("status")
        if not isinstance(status, str) or status not in STATUSES:
            raise InventoryError(f"{item_id}: unsupported status: {status}")
        evidence = item.get("evidence")
        if not isinstance(evidence, list) or not evidence or not all(_nonempty(x) for x in evidence):
            raise InventoryError(f"{item_id}: evidence must be a non-empty array of references")
        _date(item.get("discovered_at"), "discovered_at", item_id)
        dimensions: dict[str, int] = {}
        for field in DIMENSIONS:
            value = item.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
                raise InventoryError(f"{item_id}: {field} must be an integer from 1 to 5")
            dimensions[field] = value
        decision = item.get("decision")
        if status == "accepted":
            if not isinstance(decision, dict):
                raise InventoryError(f"{item_id}: accepted debt requires a decision record")
            for field in ("rationale", "accepted_by"):
                if not _nonempty(decision.get(field)):
                    raise InventoryError(f"{item_id}: accepted debt requires decision.{field}")
            if _date(decision.get("review_by"), "decision.review_by", item_id) < today:
                raise InventoryError(f"{item_id}: accepted debt review date has expired")
        if status == "resolved" and not _nonempty(item.get("resolution_evidence")):
            raise InventoryError(f"{item_id}: resolved debt requires resolution_evidence")
        score = round(dimensions["impact"] * dimensions["urgency"] *
                      dimensions["recurrence"] / dimensions["effort"], 2)
        normalized.append({**item, "priority_score": score, "priority_dimensions": dimensions})
    normalized.sort(key=lambda x: (-x["priority_score"], x["id"]))
    counts = {status: sum(1 for item in normalized if item["status"] == status)
              for status in sorted(STATUSES)}
    return {"schema_version": 1, "inventory_valid": True, "item_count": len(normalized),
            "status_counts": counts, "items": normalized,
            "scoring_note": "impact x urgency x recurrence / effort; triage heuristic, not an objective debt measure"}

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=ROOT / "config/technical-debt.json")
    parser.add_argument("--json", action="store_true", help="print the complete normalized report as JSON")
    args = parser.parse_args(argv)
    try:
        report = validate_inventory(json.loads(args.inventory.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, InventoryError) as exc:
        print(f"technical-debt: invalid inventory: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"Technical debt inventory valid: {report['item_count']} records")
        for status, count in report["status_counts"].items():
            if count:
                print(f"  {status}: {count}")
        for item in report["items"]:
            print(f"  {item['priority_score']:>6.2f}  {item['status']:<12} {item['id']} — {item['title']}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
