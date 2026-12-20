#!/usr/bin/env python3
"""Offline, read-only checkout identity and revision verification for FSA."""
from __future__ import annotations
import argparse, json, re, subprocess
from pathlib import Path

SHA = re.compile(r"^[0-9a-f]{40}$")

class CheckoutError(ValueError):
    pass

def inspect_checkout(root: Path, checkout: str, expected_revision: str) -> dict:
    if not isinstance(expected_revision, str) or not SHA.fullmatch(expected_revision):
        raise CheckoutError("expected_revision must be a full immutable commit SHA")
    base = root.resolve(strict=True)
    candidate = Path(checkout)
    if candidate.is_absolute():
        raise CheckoutError("checkout path must be relative")
    current = base / candidate
    if current.is_symlink():
        raise CheckoutError("symlinked checkout is not accepted")
    resolved = current.resolve(strict=True)
    if not resolved.is_relative_to(base) or not resolved.is_dir():
        raise CheckoutError("checkout must be an existing directory beneath root")
    proc = subprocess.run(["git", "-C", str(resolved), "rev-parse", "--verify", "HEAD^{commit}"],
                          capture_output=True, text=True, timeout=10, check=False)
    if proc.returncode:
        raise CheckoutError("checkout is not a readable Git worktree")
    actual = proc.stdout.strip()
    if not SHA.fullmatch(actual) or actual != expected_revision:
        raise CheckoutError("checkout HEAD does not match expected_revision")
    return {"checkout": candidate.as_posix(), "expected_revision": expected_revision,
            "verified_revision": actual, "status": "verified",
            "effects": {"network": False, "filesystem_write": False, "git_mutation": False}}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--root",type=Path,required=True)
    p.add_argument("--checkout",required=True); p.add_argument("--revision",required=True)
    a=p.parse_args()
    try: print(json.dumps(inspect_checkout(a.root,a.checkout,a.revision),sort_keys=True))
    except (CheckoutError,OSError,subprocess.TimeoutExpired) as e: p.error(str(e))
if __name__=="__main__": main()
