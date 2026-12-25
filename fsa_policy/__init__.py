"""Offline, deterministic policy evaluation primitives for FSA."""
from .evaluator import evaluate_policy, policy_digest

__all__ = ["evaluate_policy", "policy_digest"]
