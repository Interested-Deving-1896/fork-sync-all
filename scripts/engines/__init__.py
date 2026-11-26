"""Provider-neutral, side-effect-free planning and execution guard primitives.

These modules do not schedule work, invoke providers, or write to repositories.
Callers own persistence, dispatch, authorization, and policy enforcement.
"""
