"""Offline, read-only Agnostic Merge-Containment Engine."""
from .engine import assess, classify_route, plan_containment, build_report

__all__ = ["assess", "classify_route", "plan_containment", "build_report"]
