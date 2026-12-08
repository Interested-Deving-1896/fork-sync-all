#!/usr/bin/env python3
"""Import one source branch into a new namespaced branch without mirroring refs."""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse


def validate_branch(name: str, *, namespaced: bool = False) -> str:
    if not name or name.startswith("refs/") or name.endswith(".lock"):
        raise ValueError(f"invalid branch name: {name!r}")
    if any(ch.isspace() for ch in name) or name.startswith("-"):
        raise ValueError(f"invalid branch name: {name!r}")
    check = subprocess.run(
        ["git", "check-ref-format", "--branch", name],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if check.returncode != 0:
        raise ValueError(f"invalid Git branch name: {name!r}")
    if namespaced and "/" not in name:
        raise ValueError("target branch must be namespaced (for example: component/main)")
    return name


def validate_source_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "github.com":
        raise ValueError("source URL must be an HTTPS GitHub URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("source URL must not contain credentials, query, or fragment")
    if not re.fullmatch(r"/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?", parsed.path):
        raise ValueError("source URL must identify one GitHub owner/repository")
    return url.rstrip("/").removesuffix(".git")


def parse_refs(output: str) -> dict[str, str]:
    refs: dict[str, str] = {}
    for line in output.splitlines():
        if not line.strip():
            continue
        sha, ref = line.split("\t", 1)
        refs[ref] = sha
    return refs


def assert_target_ref_absent(refs: dict[str, str], target_ref: str) -> None:
    if target_ref in refs:
        raise ValueError(f"target ref already exists; refusing to overwrite: {target_ref}")


def assert_refs_preserved(
    before: dict[str, str], after: dict[str, str], target_ref: str, source_sha: str
) -> None:
    for ref, sha in before.items():
        if after.get(ref) != sha:
            raise RuntimeError(f"pre-existing target ref changed or disappeared: {ref}")
    if set(after) != set(before) | {target_ref}:
        raise RuntimeError("target ref set changed unexpectedly")
    if after.get(target_ref) != source_sha:
        raise RuntimeError("imported target ref does not point to the selected source commit")


def run_git(args: list[str], *, env: dict[str, str] | None = None) -> str:
    completed = subprocess.run(
        ["git", *args], check=True, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env=env,
    )
    return completed.stdout.strip()


def authenticated_git_env(token: str) -> dict[str, str]:
    env = os.environ.copy()
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    env.update({
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "http.extraheader",
        "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {basic}",
        "GIT_TERMINAL_PROMPT": "0",
    })
    return env


def verify_target_repository(owner_repo: str, token: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", owner_repo):
        raise ValueError("target repository must be owner/name")
    request = urllib.request.Request(
        f"https://api.github.com/repos/{owner_repo}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            metadata = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"target repository preflight failed (HTTP {exc.code})") from None
    if metadata.get("full_name", "").lower() != owner_repo.lower():
        raise RuntimeError("GitHub returned an unexpected target repository")
    if metadata.get("archived"):
        raise RuntimeError("target repository is archived; refusing import")


def validate_mode_options(mirror_to_osp_ooc: str, ongoing_sync: str) -> None:
    if mirror_to_osp_ooc.lower() == "true":
        raise ValueError("namespaced imports cannot enable OSP/OOC mirroring")
    if ongoing_sync.lower() == "true":
        raise ValueError("namespaced imports cannot enable ongoing sync")


def build_push_args(target_remote: str, target_ref: str) -> list[str]:
    return ["push", "--no-follow-tags", target_remote, f"HEAD:{target_ref}"]


def remote_refs(remote: str, env: dict[str, str]) -> dict[str, str]:
    return parse_refs(run_git(["ls-remote", "--refs", remote], env=env))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--source-branch", required=True)
    parser.add_argument("--target-repo", required=True)
    parser.add_argument("--target-branch", required=True)
    args = parser.parse_args()

    try:
        source_url = validate_source_url(args.source_url)
        source_branch = validate_branch(args.source_branch)
        target_branch = validate_branch(args.target_branch, namespaced=True)
        validate_mode_options(
            os.getenv("MIRROR_TO_OSP_OOC", "false"),
            os.getenv("ONGOING_SYNC", "false"),
        )
        token = os.environ.get("GH_TOKEN", "")
        if not token:
            raise ValueError("GH_TOKEN is required through the repository secret")
        verify_target_repository(args.target_repo, token)

        target_remote = f"https://github.com/{args.target_repo}.git"
        target_env = authenticated_git_env(token)
        before = remote_refs(target_remote, target_env)
        target_ref = f"refs/heads/{target_branch}"
        assert_target_ref_absent(before, target_ref)

        source_heads = run_git(
            ["ls-remote", "--exit-code", "--heads", source_url, f"refs/heads/{source_branch}"]
        )
        if not source_heads:
            raise RuntimeError("selected source branch does not exist")

        with tempfile.TemporaryDirectory(prefix="fsa-namespaced-import-") as temp:
            checkout = str(Path(temp) / "source")
            run_git([
                "clone", "--no-tags", "--single-branch", "--branch",
                source_branch, source_url, checkout,
            ])
            source_sha = run_git(["-C", checkout, "rev-parse", "HEAD"])
            # One explicit branch refspec; suppress config-driven tag following.
            run_git(["-C", checkout, *build_push_args(target_remote, target_ref)], env=target_env)

        after = remote_refs(target_remote, target_env)
        assert_refs_preserved(before, after, target_ref, source_sha)
        print(json.dumps({
            "status": "success",
            "source": source_url,
            "source_branch": source_branch,
            "source_sha": source_sha,
            "target_repo": args.target_repo,
            "target_ref": target_ref,
            "preexisting_refs_preserved": len(before),
            "tags_pushed": False,
        }, indent=2))
        return 0
    except (ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"namespaced import refused/failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
