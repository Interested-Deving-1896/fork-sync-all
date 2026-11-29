#!/usr/bin/env python3
"""Build a lease-protected, dry-run Git push preview from a history plan.

This utility only emits an argv array. It never invokes git push.
"""
import argparse
import json
import re
import sys
from pathlib import Path

SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
REMOTE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")


def build_preview(plan, remote, selected_refs):
    if not REMOTE.fullmatch(remote):
        raise ValueError("remote must be a configured remote name, not a URL or credential-bearing string")
    if plan.get("dry_run") is not True or plan.get("apply") is not False:
        raise ValueError("transport preview requires a read-only dry-run plan")
    operations = plan.get("operations")
    if not isinstance(operations, list):
        raise ValueError("plan has no operations array")
    by_ref = {item.get("ref"): item for item in operations}
    if selected_refs:
        missing = sorted(set(selected_refs) - set(by_ref))
        if missing:
            raise ValueError("requested refs are absent from the plan: " + ", ".join(missing))
        chosen = [by_ref[name] for name in selected_refs]
    else:
        if plan.get("status") != "planned":
            raise ValueError("plan contains conflicts or manual-review items; select only individually reviewed refs")
        chosen = operations

    previews = []
    for item in chosen:
        action = item.get("action")
        if action == "no_op":
            continue
        if action not in {"create", "fast_forward"}:
            raise ValueError("ref is not transport-safe: " + str(item.get("ref")))
        source_ref = item.get("ref")
        destination_ref = item.get("ref")
        source_sha = item.get("source_sha")
        old_sha = item.get("expected_old_sha")
        if not isinstance(source_ref, str) or not source_ref.startswith(("refs/heads/", "refs/tags/")):
            raise ValueError("ref namespace is not allowlisted")
        if not isinstance(source_sha, str) or not SHA.fullmatch(source_sha):
            raise ValueError("source SHA is missing or malformed for " + source_ref)
        if old_sha is not None and (not isinstance(old_sha, str) or not SHA.fullmatch(old_sha)):
            raise ValueError("expected-old SHA is malformed for " + source_ref)
        lease = "--force-with-lease=" + destination_ref + ":" + (old_sha or "")
        previews.append({
            "ref": source_ref,
            "action": action,
            "expected_old_sha": old_sha,
            "argv": ["git", "push", "--dry-run", "--porcelain", lease,
                     remote, source_ref + ":" + destination_ref],
            "executed": False,
        })
    return {
        "schema_version": "1.0",
        "mode": "transport_argv_preview",
        "dry_run": True,
        "apply": False,
        "remote_alias": remote,
        "operations": previews,
        "safety": {
            "git_push_invoked": False,
            "remote_refs_mutated": False,
            "lease_option_present_in_preview": True,\n            "force_push_executed": False,
            "deletion_enabled": False,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--remote", required=True)
    parser.add_argument("--ref", action="append", default=[],
                        help="explicitly select a reviewed ref; repeat for multiple refs")
    args = parser.parse_args()
    try:
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
        result = build_preview(plan, args.remote, args.ref)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print("git-transport-plan: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
