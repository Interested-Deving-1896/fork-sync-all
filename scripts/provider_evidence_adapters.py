#!/usr/bin/env python3
"""Read-only GitHub/GitLab evidence adapters for the layered change-gate contract.

The adapters accept an authenticated, GET-only provider client by dependency
injection. They never construct credentials, make writes, dispatch workflows,
approve, merge, comment, label, or mutate provider state.
"""
from __future__ import annotations

from typing import Any, Protocol


class ProviderEvidenceError(ValueError):
    """Provider data is incomplete, ambiguous, or not bound to the requested refs."""


class ReadOnlyEvidenceClient(Protocol):
    """Minimal read-only methods required from a provider-specific API client."""


def _required_checks(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(items, list) or not items:
        raise ProviderEvidenceError("required-check policy must be a non-empty list")
    result = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            raise ProviderEvidenceError("required-check entries must be objects")
        name, identity = item.get("name"), item.get("workflow_identity")
        if not isinstance(name, str) or not name.strip() or not isinstance(identity, str) or not identity.strip():
            raise ProviderEvidenceError("each required check needs non-empty name and workflow_identity")
        key = (name, identity)
        if key in seen:
            raise ProviderEvidenceError(f"duplicate required-check policy: {name} / {identity}")
        seen.add(key)
        result.append({"name": name, "workflow_identity": identity})
    return result


def _sha(value: Any) -> bool:
    return isinstance(value, str) and len(value) in (40, 64) and all(c in "0123456789abcdefABCDEF" for c in value)


def _branch_sha(branch: Any, label: str) -> str:
    if not isinstance(branch, dict):
        raise ProviderEvidenceError(f"{label} branch response is missing")
    commit = branch.get("commit")
    sha = commit.get("id") if isinstance(commit, dict) else None
    if not sha:
        sha = commit.get("sha") if isinstance(commit, dict) else None
    if not _sha(sha):
        raise ProviderEvidenceError(f"{label} branch does not expose a full commit SHA")
    return sha


def _conclusion(status: Any, conclusion: Any = None) -> tuple[str, str]:
    raw = conclusion or status
    mapping = {
        "success": "success", "failure": "failure", "failed": "failure",
        "cancelled": "cancelled", "canceled": "cancelled",
        "skipped": "skipped", "neutral": "neutral",
    }
    if status in ("completed", "success", "failed", "canceled", "cancelled", "skipped"):
        return "completed", mapping.get(raw, "unknown")
    if status in ("queued", "pending", "created", "running", "in_progress", "waiting_for_resource", "preparing", "manual"):
        return "pending", "pending"
    return "unknown", "unknown"


def _check(name: str, repository: str, event: str, workflow_identity: str,
           run_id: Any, run_attempt: Any, observed_at: str, head_sha: str,
           base_sha: str, status: Any, conclusion: Any = None) -> dict[str, Any]:
    if not isinstance(run_id, (str, int)) or str(run_id).strip() == "":
        raise ProviderEvidenceError(f"check {name!r} has no provider run/job ID")
    if not isinstance(run_attempt, int) or isinstance(run_attempt, bool) or run_attempt < 1:
        raise ProviderEvidenceError(f"check {name!r} has no positive run attempt")
    normalized_status, normalized_conclusion = _conclusion(status, conclusion)
    return {
        "name": name, "repository": repository, "event": event,
        "workflow_identity": workflow_identity, "run_id": run_id,
        "run_attempt": run_attempt, "observed_at": observed_at,
        "head_sha": head_sha, "base_sha": base_sha,
        "status": normalized_status, "conclusion": normalized_conclusion,
    }


def _finish_head(head_sha: str, base_sha: str, required: list[dict[str, Any]],
                 checks: list[dict[str, Any]]) -> dict[str, Any]:
    requirements = []
    for expected in required:
        matches = [c for c in checks if c["name"] == expected["name"]
                   and c["workflow_identity"] == expected["workflow_identity"]
                   and c["head_sha"] == head_sha and c["base_sha"] == base_sha]
        if len(matches) != 1:
            raise ProviderEvidenceError(
                f"required check {expected['name']!r} / {expected['workflow_identity']!r} "
                f"has {len(matches)} exact-head/base observations; exactly one is required"
            )
        match = matches[0]
        requirements.append({
            "name": expected["name"], "workflow_identity": expected["workflow_identity"],
            "run_id": match["run_id"], "run_attempt": match["run_attempt"],
        })
    return {"head_sha": head_sha, "base_sha": base_sha,
            "required_checks": requirements, "checks": checks}


class GitHubEvidenceAdapter:
    """Collect a PR snapshot from an injected GitHub read-only client.

    Client methods: get_pull_request(repo, number), get_branch(repo, branch),
    list_workflow_runs(repo, head_sha, event), and
    list_workflow_run_jobs(repo, run_id, run_attempt).
    """

    def __init__(self, client: Any):
        self.client = client

    def collect(self, repository: str, pull_number: int, required_checks: list[dict[str, Any]],
                observed_at: str) -> dict[str, Any]:
        required = _required_checks(required_checks)
        pr = self.client.get_pull_request(repository, pull_number)
        head, base = pr.get("head"), pr.get("base")
        if not isinstance(head, dict) or not isinstance(base, dict):
            raise ProviderEvidenceError("GitHub PR head/base metadata is missing")
        head_repo = (head.get("repo") or {}).get("full_name")
        base_repo = (base.get("repo") or {}).get("full_name")
        head_branch, base_branch = head.get("ref"), base.get("ref")
        head_sha, base_sha = head.get("sha"), base.get("sha")
        if not all(isinstance(v, str) and v.strip() for v in (head_repo, base_repo, head_branch, base_branch)):
            raise ProviderEvidenceError("GitHub PR source/target repository or branch identity is incomplete")
        if not _sha(head_sha) or not _sha(base_sha):
            raise ProviderEvidenceError("GitHub PR head/base is not pinned to full commit SHAs")

        source_ref = self.client.get_branch(head_repo, head_branch)
        target_ref = self.client.get_branch(base_repo, base_branch)
        source_ref_sha, target_ref_sha = _branch_sha(source_ref, "source"), _branch_sha(target_ref, "target")
        pr_number_from_payload = pr.get("number")
        if not isinstance(pr_number_from_payload, int) or pr_number_from_payload != pull_number:
            raise ProviderEvidenceError("GitHub PR identity does not match the requested pull number")
        checks: list[dict[str, Any]] = []
        runs = self.client.list_workflow_runs(repository, head_sha, "pull_request")
        for run in runs:
            if run.get("event") != "pull_request" or run.get("head_sha") != head_sha:
                continue
            run_id, attempt = run.get("id"), run.get("run_attempt")
            identity = run.get("path")
            run_repo = (run.get("repository") or {}).get("full_name") or repository
            if not isinstance(identity, str) or not identity.strip():
                continue
            run_prs = run.get("pull_requests") or []
            if not run_prs or not any(
                x.get("number") == pull_number and (x.get("base") or {}).get("sha") == base_sha
                for x in run_prs if isinstance(x, dict)
            ):
                continue
            for job in self.client.list_workflow_run_jobs(repository, run_id, attempt):
                job_name = job.get("name")
                if not isinstance(job_name, str) or not job_name.strip():
                    continue
                checks.append(_check(
                    job_name, run_repo, "pull_request", identity, run_id, attempt,
                    observed_at, head_sha, base_sha, job.get("status"), job.get("conclusion")
                ))

        request = {
            "provider": "github", "request_id": str(pr_number_from_payload),
            "state": pr.get("state"), "draft": pr.get("draft"),
            "source_project": head_repo, "target_project": base_repo,
            "source_branch": head_branch, "target_branch": base_branch,
            "author": (pr.get("user") or {}).get("login"),
            "expected_head_sha": head_sha, "expected_target_sha": base_sha,
        }
        branch = {
            "observed_at": observed_at, "source_project": head_repo, "source_branch": head_branch,
            "source_sha": source_ref_sha, "source_ref_exists": True,
            "target_project": base_repo, "target_branch": base_branch, "target_sha": target_ref_sha,
            "target_ref_exists": True, "comparison_consistent": source_ref_sha == head_sha and target_ref_sha == base_sha,
            "protected": target_ref.get("protected") if isinstance(target_ref.get("protected"), bool) else None,
        }
        return {"request": request, "branch": branch,
                "head": _finish_head(head_sha, base_sha, required, checks)}


class GitLabEvidenceAdapter:
    """Collect an MR snapshot from an injected GitLab read-only client.

    Client methods: get_merge_request(project, iid), get_branch(project, branch),
    list_merge_request_pipelines(project, iid), and list_pipeline_jobs(project, pipeline_id).
    GitLab job IDs are used as unique run IDs; run_attempt=1 because each job
    execution has its own immutable provider job ID. Duplicate job names remain
    ambiguous and fail closed.
    """

    def __init__(self, client: Any):
        self.client = client

    def collect(self, target_project: str, merge_request_iid: int,
                required_checks: list[dict[str, Any]], observed_at: str) -> dict[str, Any]:
        required = _required_checks(required_checks)
        mr = self.client.get_merge_request(target_project, merge_request_iid)
        source_project = (mr.get("source_project") or {}).get("path_with_namespace")
        actual_target = (mr.get("target_project") or {}).get("path_with_namespace") or target_project
        source_branch, target_branch = mr.get("source_branch"), mr.get("target_branch")
        diff_refs = mr.get("diff_refs") or {}
        # GitLab diff_refs.start_sha is the target branch tip for this diff version;
        # diff_refs.base_sha is the merge base and must not be used as the expected target SHA.
        head_sha, base_sha = diff_refs.get("head_sha"), diff_refs.get("start_sha")
        if not all(isinstance(v, str) and v.strip() for v in (source_project, actual_target, source_branch, target_branch)):
            raise ProviderEvidenceError("GitLab MR source/target project or branch identity is incomplete")
        if not _sha(head_sha) or not _sha(base_sha):
            raise ProviderEvidenceError("GitLab MR diff refs do not expose exact full head/base SHAs")

        source_ref = self.client.get_branch(source_project, source_branch)
        target_ref = self.client.get_branch(actual_target, target_branch)
        source_ref_sha, target_ref_sha = _branch_sha(source_ref, "source"), _branch_sha(target_ref, "target")
        checks: list[dict[str, Any]] = []
        # Use the MR-scoped endpoint/client method so identical source SHAs from
        # another MR cannot be mistaken for this request's pipeline evidence.
        pipelines = self.client.list_merge_request_pipelines(actual_target, merge_request_iid)
        for pipeline in pipelines:
            pipeline_id = pipeline.get("id")
            if not pipeline_id or pipeline.get("source") != "merge_request_event" or pipeline.get("sha") != head_sha:
                continue
            for job in self.client.list_pipeline_jobs(actual_target, pipeline_id):
                name = job.get("name")
                if not isinstance(name, str) or not name.strip():
                    continue
                checks.append(_check(
                    name, actual_target, "merge_request", name, job.get("id"), 1,
                    observed_at, head_sha, base_sha, job.get("status")
                ))

        mr_state = mr.get("state")
        normalized_state = "open" if mr_state in ("opened", "open") else "closed" if mr_state == "closed" else mr_state
        draft_value = mr.get("draft") if isinstance(mr.get("draft"), bool) else None
        request = {
            "provider": "gitlab", "request_id": str(mr.get("iid", merge_request_iid)),
            "state": normalized_state, "draft": draft_value,
            "source_project": source_project, "target_project": actual_target,
            "source_branch": source_branch, "target_branch": target_branch,
            "author": (mr.get("author") or {}).get("username"),
            "expected_head_sha": head_sha, "expected_target_sha": base_sha,
        }
        branch = {
            "observed_at": observed_at, "source_project": source_project, "source_branch": source_branch,
            "source_sha": source_ref_sha, "source_ref_exists": True,
            "target_project": actual_target, "target_branch": target_branch, "target_sha": target_ref_sha,
            "target_ref_exists": True, "comparison_consistent": source_ref_sha == head_sha and target_ref_sha == base_sha,
            "protected": target_ref.get("protected") if isinstance(target_ref.get("protected"), bool) else None,
        }
        return {"request": request, "branch": branch,
                "head": _finish_head(head_sha, base_sha, required, checks)}


# ── Authenticated, GET-only REST clients ──────────────────────────────────────
# These clients accept credentials from their caller. They never read secrets
# from disk/environment and expose no mutation method.

import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Mapping


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Reject redirects so an authorization header cannot cross origins."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class UrllibGetTransport:
    """Small standard-library HTTPS GET transport with bounded response size."""

    def __init__(self, max_response_bytes: int = 8 *  1024 * 1024):
        self.max_response_bytes = max_response_bytes
        self.opener = urllib.request.build_opener(_NoRedirect)

    def get(self, url: str, headers: dict[str, str], timeout: float) -> tuple[bytes, Mapping[str, str]]:
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with self.opener.open(request, timeout=timeout) as response:
                body = response.read(self.max_response_bytes + 1)
                if len(body) > self.max_response_bytes:
                    raise ProviderEvidenceError("provider response exceeded the configured size limit")
                return body, dict(response.headers.items())
        except urllib.error.HTTPError as exc:
            # Do not echo response bodies or request headers; they may contain
            # provider-specific details and should not enter logs by default.
            raise ProviderEvidenceError(f"provider GET failed with HTTP {exc.code}") from None
        except ProviderEvidenceError:
            raise
        except Exception as exc:
            raise ProviderEvidenceError(f"provider GET failed ({type(exc).__name__})") from None


class _ReadOnlyRestClient:
    def __init__(self, base_url: str, token: str, transport: Any = None, timeout: float = 15.0):
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("provider API base URL must be an HTTPS origin/path without userinfo, query, or fragment")
        if not isinstance(token, str) or not token.strip():
            raise ValueError("a caller-supplied provider token is required")
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValueError("timeout must be positive")
        self.base_url = base_url.rstrip("/")
        self.origin = (parsed.scheme, parsed.netloc)
        self.token = token
        self.transport = transport or UrllibGetTransport()
        self.timeout = float(timeout)

    def _headers(self) -> dict[str, str]:
        raise NotImplementedError

    def _get(self, path: str, params: dict[str, Any] | None = None) -> tuple[Any, Mapping[str, str]]:
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params, doseq=True)
        parsed = urllib.parse.urlsplit(url)
        if (parsed.scheme, parsed.netloc) != self.origin:
            raise ProviderEvidenceError("provider pagination attempted to leave the configured HTTPS origin")
        try:
            body, headers = self.transport.get(url, self._headers(), self.timeout)
            if not isinstance(body, (bytes, bytearray)):
                raise ProviderEvidenceError("provider transport returned a non-byte response")
            data = json.loads(body.decode("utf-8"))
        except ProviderEvidenceError:
            raise
        except Exception as exc:
            raise ProviderEvidenceError(f"provider response could not be decoded ({type(exc).__name__})") from None
        return data, {str(k).lower(): str(v) for k, v in headers.items()}

    def _paginate(self, path: str, params: dict[str, Any], collection_key: str | None = None) -> list[dict[str, Any]]:
        page = 1
        collected: list[dict[str, Any]] = []
        total_count = None
        while page <= 100:
            query = dict(params)
            query.update({"per_page": 100, "page": page})
            data, headers = self._get(path, query)
            if collection_key is None:
                if not isinstance(data, list):
                    raise ProviderEvidenceError("provider list endpoint did not return an array")
                items = data
            else:
                if not isinstance(data, dict) or not isinstance(data.get(collection_key), list):
                    raise ProviderEvidenceError(f"provider response is missing {collection_key}")
                items = data[collection_key]
                count = data.get("total_count")
                if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
                    total_count = count
            if any(not isinstance(item, dict) for item in items):
                raise ProviderEvidenceError("provider list contains a non-object item")
            collected.extend(items)
            if total_count is not None:
                if len(collected) >= total_count:
                    return collected
                page += 1
                continue
            next_page = headers.get("x-next-page")
            if next_page:
                try:
                    page = int(next_page)
                except ValueError:
                    raise ProviderEvidenceError("provider pagination returned an invalid next-page value") from None
                continue
            if len(items) == 100:
                page += 1
                continue
            return collected
        raise ProviderEvidenceError("provider pagination exceeded 100 pages; evidence is incomplete")


class GitHubRestEvidenceClient(_ReadOnlyRestClient):
    """GitHub REST read client. Required token permissions: pull-requests:read,
    actions:read, and contents:read. Only GET endpoints are exposed.
    """

    def __init__(self, token: str, transport: Any = None, timeout: float = 15.0):
        super().__init__("https://api.github.com", token, transport, timeout)

    def _headers(self) -> dict[str, str]:
        return {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    @staticmethod
    def _repo(repo: str) -> str:
        if not isinstance(repo, str) or repo.count("/") != 1 or any(not x for x in repo.split("/")):
            raise ValueError("GitHub repository must be owner/name")
        return urllib.parse.quote(repo, safe="/")

    def get_pull_request(self, repo: str, number: int) -> dict[str, Any]:
        data, _ = self._get(f"/repos/{self._repo(repo)}/pulls/{int(number)}")
        if not isinstance(data, dict):
            raise ProviderEvidenceError("GitHub pull request endpoint returned a non-object")
        return data

    def get_branch(self, repo: str, branch: str) -> dict[str, Any]:
        path = urllib.parse.quote(branch, safe="")
        data, _ = self._get(f"/repos/{self._repo(repo)}/branches/{path}")
        if not isinstance(data, dict):
            raise ProviderEvidenceError("GitHub branch endpoint returned a non-object")
        return data

    def list_workflow_runs(self, repo: str, head_sha: str, event: str) -> list[dict[str, Any]]:
        return self._paginate(
            f"/repos/{self._repo(repo)}/actions/runs",
            {"head_sha": head_sha, "event": event}, "workflow_runs",
        )

    def list_workflow_run_jobs(self, repo: str, run_id: int, run_attempt: int) -> list[dict[str, Any]]:
        return self._paginate(
            f"/repos/{self._repo(repo)}/actions/runs/{int(run_id)}/attempts/{int(run_attempt)}/jobs",
            {}, "jobs",
        )


class GitLabRestEvidenceClient(_ReadOnlyRestClient):
    """GitLab REST read client. Required token scope: read_api.
    Only GET endpoints are exposed; project paths are URL-encoded as one segment.
    """

    def __init__(self, base_url: str, token: str, transport: Any = None, timeout: float = 15.0):
        super().__init__(base_url, token, transport, timeout)

    def _headers(self) -> dict[str, str]:
        return {"PRIVATE-TOKEN": self.token, "Accept": "application/json"}

    @staticmethod
    def _project(project: str) -> str:
        if not isinstance(project, str) or not project.strip():
            raise ValueError("GitLab project path or ID is required")
        return urllib.parse.quote(project, safe="")

    def get_merge_request(self, project: str, iid: int) -> dict[str, Any]:
        data, _ = self._get(f"/projects/{self._project(project)}/merge_requests/{int(iid)}")
        if not isinstance(data, dict):
            raise ProviderEvidenceError("GitLab merge request endpoint returned a non-object")
        return data

    def get_branch(self, project: str, branch: str) -> dict[str, Any]:
        data, _ = self._get(
            f"/projects/{self._project(project)}/repository/branches/{urllib.parse.quote(branch, safe='')}"
        )
        if not isinstance(data, dict):
            raise ProviderEvidenceError("GitLab branch endpoint returned a non-object")
        return data

    def list_merge_request_pipelines(self, project: str, iid: int) -> list[dict[str, Any]]:
        return self._paginate(f"/projects/{self._project(project)}/merge_requests/{int(iid)}/pipelines", {})

    def list_pipeline_jobs(self, project: str, pipeline_id: int) -> list[dict[str, Any]]:
        return self._paginate(f"/projects/{self._project(project)}/pipelines/{int(pipeline_id)}/jobs", {})
