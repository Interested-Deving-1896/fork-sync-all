#!/usr/bin/env python3
"""Collect read-only local Git commit/ref evidence for FSA committed reports."""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

SHA_RE = re.compile(r"^[0-9a-fA-F]{40,64}$")


class GitEvidenceError(ValueError):
    pass


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if check and result.returncode:
        raise GitEvidenceError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result


def collect(repo: Path, commit: str, ref: str) -> dict[str, Any]:
    if not SHA_RE.fullmatch(commit):
        raise GitEvidenceError("commit must be a full hexadecimal Git object id")
    if not ref or ref.startswith("-"):
        raise GitEvidenceError("ref must be a non-empty Git ref or revision")
    repo = repo.resolve()
    if not repo.is_dir():
        raise GitEvidenceError("repository path must be an existing directory")

    resolved_commit = git(repo, "rev-parse", "--verify", f"{commit}^{{commit}}").stdout.strip()
    if resolved_commit.lower() != commit.lower():
        raise GitEvidenceError("Git resolved a different commit object than requested")
    resolved_ref = git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}").stdout.strip()
    if not SHA_RE.fullmatch(resolved_ref):
        raise GitEvidenceError("ref did not resolve to a commit")
    ancestry = git(repo, "merge-base", "--is-ancestor", resolved_commit, resolved_ref, check=False)
    reachable = ancestry.returncode == 0
    if ancestry.returncode not in (0, 1):
        raise GitEvidenceError(ancestry.stderr.strip() or "could not determine commit reachability")

    metadata = git(
        repo, "show", "-s",
        "--format=%H%x00%P%x00%an%x00%ae%x00%aI%x00%cn%x00%ce%x00%cI",
        resolved_commit,
    ).stdout.rstrip("\n").split("\x00")
    if len(metadata) != 8:
        raise GitEvidenceError("Git returned incomplete commit metadata")
    sha, parents, author, author_email, authored_at, committer, committer_email, committed_at = metadata
    # Compare against only the first parent; root commits use the root-aware diff-tree form.
    if parents:
        first_parent = parents.split()[0]
        changed = git(repo, "diff", "--name-status", "-r", first_parent, resolved_commit).stdout.splitlines()
        stat = git(repo, "diff", "--shortstat", first_parent, resolved_commit).stdout.strip()
    else:
        changed = git(repo, "diff-tree", "--root", "--no-commit-id", "--name-status", "-r", resolved_commit).stdout.splitlines()
        stat = git(repo, "show", "--format=", "--shortstat", resolved_commit).stdout.strip()
    observed_at = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")

    return {
        "adapter": {"id": "reporting.git-local", "version": "1.0", "network_accessed": False, "mutations_performed": False},
        "commit": {
            "sha": sha.lower(),
            "ref": ref,
            "resolved_ref_sha": resolved_ref.lower(),
            "verification_state": "verified" if reachable else "inconclusive",
            "reachable_from_ref": reachable,
            "parents": parents.split() if parents else [],
            "author": {"name": author, "timestamp": authored_at},
            "committer": {"name": committer, "timestamp": committed_at},
            "changed_paths": changed,
            "change_summary": stat,
        },
        "evidence": [{
            "id": f"git-ref-reachability:{sha.lower()}:{resolved_ref.lower()}",
            "kind": "git_commit_ref_reachability",
            "state": "verified" if reachable else "inconclusive",
            "source_ref": f"local-git:{repo}#ref={ref}&commit={sha.lower()}",
            "observed_at": observed_at,
            "summary": "Commit object exists and is reachable from the resolved ref." if reachable else "Commit object exists but is not reachable from the resolved ref.",
        }],
        "limitations": [
            "Evidence is local to the supplied repository clone and does not prove the remote provider currently advertises this ref.",
            "Author and committer names and timestamps are commit metadata, not authenticated identity assertions; email addresses are deliberately omitted.",
            "This adapter does not push, fetch, update refs, or contact a provider.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Existing local Git repository")
    parser.add_argument("--commit", required=True, help="Full commit object id")
    parser.add_argument("--ref", required=True, help="Local ref or revision to test reachability against")
    parser.add_argument("--output", type=Path, help="Output JSON path; stdout when omitted")
    args = parser.parse_args()
    try:
        result = collect(args.repo, args.commit, args.ref)
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (OSError, GitEvidenceError) as exc:
        print(f"fsa-reporting-git: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
