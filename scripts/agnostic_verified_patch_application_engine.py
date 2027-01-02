#!/usr/bin/env python3
"""AVPAE artifact admission and local-only isolated patch application.

Patch bytes are admitted through descriptor-relative no-follow opens and
verified by bounded length and SHA-256 before being snapshotted for Git.
Application is local-only and never authorizes provider-side operations.
"""
from __future__ import annotations

import datetime
import hashlib
import os
from pathlib import Path
import re
import stat
from typing import Any


class PatchAdmissionError(ValueError):
    """Raised when an artifact cannot be safely admitted."""


_HEX_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_DRIVE = re.compile(r"^[A-Za-z]:")


def safe_relative_path(value: Any) -> str:
    """Return a normalized POSIX relative path or reject it."""
    if (not isinstance(value, str) or not value or value.startswith(("/", "\\"))
            or "\\" in value or _DRIVE.match(value) or "\x00" in value):
        raise PatchAdmissionError("artifact path must be a safe POSIX relative path")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise PatchAdmissionError("artifact path contains an unsafe component")
    return value


def open_verified_artifact_fd(root: Path, relative: str) -> int:
    """Open a regular artifact via descriptor-relative O_NOFOLLOW traversal.

    The caller owns the returned descriptor and must close it. The root itself
    must be a trusted directory selected by the caller.
    """
    relative = safe_relative_path(relative)
    if (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
            or not hasattr(os, "O_NONBLOCK")
            or os.open not in getattr(os, "supports_dir_fd", set())):
        raise PatchAdmissionError("descriptor-relative no-follow opens are unsupported")
    flags_dir = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    flags_file = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    root_fd = os.open(root, flags_dir)
    current_fd = root_fd
    try:
        for component in relative.split("/")[:-1]:
            next_fd = os.open(component, flags_dir, dir_fd=current_fd)
            if current_fd != root_fd:
                os.close(current_fd)
            current_fd = next_fd
        fd = os.open(relative.split("/")[-1], flags_file, dir_fd=current_fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            os.close(fd)
            raise PatchAdmissionError("patch artifact is not a regular file")
        return fd
    except OSError as exc:
        raise PatchAdmissionError(f"cannot safely open patch artifact: {exc}") from exc
    finally:
        if current_fd != root_fd:
            os.close(current_fd)
        os.close(root_fd)


def read_verified_artifact(root: Path, relative: str, expected_sha256: str,
                           expected_bytes: int | None, max_bytes: int) -> tuple[dict[str, Any], bytes]:
    """Return the exact bounded bytes whose digest was verified on one descriptor."""
    if not isinstance(expected_sha256, str) or not _HEX_SHA256.fullmatch(expected_sha256):
        raise PatchAdmissionError("expected_sha256 must be lowercase SHA-256")
    if expected_bytes is not None and (type(expected_bytes) is not int or expected_bytes < 0):
        raise PatchAdmissionError("expected_bytes must be a non-negative integer")
    if type(max_bytes) is not int or max_bytes < 0 or (expected_bytes is not None and expected_bytes > max_bytes):
        raise PatchAdmissionError("artifact exceeds the configured byte limit")
    fd = open_verified_artifact_fd(root, relative)
    try:
        before = os.fstat(fd)
        if expected_bytes is not None and before.st_size != expected_bytes:
            raise PatchAdmissionError("patch artifact byte-length mismatch")
        if before.st_size > max_bytes:
            raise PatchAdmissionError("patch artifact exceeds the configured byte limit")
        digest = hashlib.sha256()
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, min(1024 * 1024, max_bytes - total + 1))
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise PatchAdmissionError("patch artifact exceeds the configured byte limit")
            chunks.append(chunk)
            digest.update(chunk)
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
            raise PatchAdmissionError("patch artifact changed while being verified")
        actual = digest.hexdigest()
        if expected_bytes is not None and total != expected_bytes:
            raise PatchAdmissionError("patch artifact byte-length mismatch")
        if actual != expected_sha256:
            raise PatchAdmissionError("patch artifact digest mismatch")
        metadata = {
            "path": safe_relative_path(relative),
            "sha256": actual,
            "byte_length": total,
            "verified": True,
        }
        return metadata, b"".join(chunks)
    finally:
        os.close(fd)


def verify_artifact(root: Path, relative: str, expected_sha256: str,
                    expected_bytes: int | None, max_bytes: int) -> dict[str, Any]:
    """Verify a bounded artifact from one already-opened, no-follow descriptor."""
    metadata, _ = read_verified_artifact(root, relative, expected_sha256, expected_bytes, max_bytes)
    return metadata


def _write_verified_snapshot(parent: Path, payload: bytes, sequence: int) -> Path:
    """Persist verified bytes in a private engine-owned file for Git to consume."""
    fd, name = tempfile.mkstemp(prefix=f"avpae-patch-{sequence}-", suffix=".patch", dir=parent)
    path = Path(name)
    try:
        os.fchmod(fd, 0o400)
        view = memoryview(payload)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise PatchAdmissionError("could not persist verified patch snapshot")
            view = view[written:]
        os.fsync(fd)
    except Exception:
        os.close(fd)
        path.unlink(missing_ok=True)
        raise
    else:
        os.close(fd)
    return path


# Local execution is deliberately separate from artifact admission. The caller
# supplies a local source repository and an artifact root; AVPAE creates a fresh
# clone so application cannot touch the source index, worktree, or refs.
import json
import shutil
import signal
import subprocess
import tempfile
import unicodedata
import uuid



def _run_process(args: list[str], *, timeout: int, input: bytes | str | None = None,
                 **kwargs: Any) -> subprocess.CompletedProcess:
    """Run a bounded child and kill its entire process group on timeout.

    Linux/POSIX execution starts a fresh session so Git helpers or other
    descendants cannot outlive a timed-out AVPAE command. Non-POSIX fallback
    kills only the direct child and is not a qualified process-tree boundary.
    """
    check = kwargs.pop("check", False)
    if input is not None:
        kwargs.setdefault("stdin", subprocess.PIPE)
    kwargs.setdefault("start_new_session", os.name == "posix")
    process = subprocess.Popen(args, **kwargs)
    try:
        stdout, stderr = process.communicate(input=input, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        if os.name == "posix":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            process.kill()
        stdout, stderr = process.communicate()
        raise subprocess.TimeoutExpired(
            args, timeout, output=stdout if stdout is not None else exc.output,
            stderr=stderr if stderr is not None else exc.stderr,
        ) from exc
    completed = subprocess.CompletedProcess(args, process.returncode, stdout, stderr)
    if check and process.returncode:
        raise subprocess.CalledProcessError(
            process.returncode, args, output=stdout, stderr=stderr
        )
    return completed


def _git(repo: Path, *args: str, timeout: int = 30) -> str:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_PAGER": "cat",
        "GIT_CONFIG_COUNT": "3",
        "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": os.devnull,
        "GIT_CONFIG_KEY_1": "protocol.file.allow",
        "GIT_CONFIG_VALUE_1": "always",
        "GIT_CONFIG_KEY_2": "core.fsmonitor",
        "GIT_CONFIG_VALUE_2": "false",
    }
    try:
        result = _run_process(
            ["git", "-C", str(repo), *args], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", timeout=timeout, env=env,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PatchAdmissionError(f"Git operation unavailable or timed out: {exc}") from exc
    if result.returncode:
        raise PatchAdmissionError(
            f"Git operation failed ({result.returncode}): {result.stderr[-2000:]}"
        )
    return result.stdout.strip()


def _source_fingerprint(source: Path) -> dict[str, str]:
    return {
        "head": _git(source, "rev-parse", "--verify", "HEAD"),
        "tree": _git(source, "rev-parse", "HEAD^{tree}"),
        "status": _git(source, "status", "--porcelain=v1", "--untracked-files=all"),
        "refs": _git(source, "for-each-ref", "--format=%(refname) %(objectname)"),
    }



def _patch_path_inventory(payload: bytes, timeout_seconds: int) -> list[str]:
    """Ask Git to parse a patch and return its complete supported path inventory.

    Rename/copy and file-mode transitions are rejected until their old/new
    path and mode semantics have a separately reviewed contract. NUL-delimited
    numstat output preserves unusual path characters; non-UTF-8 paths fail closed.
    """
    if re.search(rb"^(?:rename|copy) (?:from|to) ", payload, re.M):
        raise PatchAdmissionError("rename and copy patch operations are not supported")
    if (re.search(rb"^(?:old mode|new mode) ", payload, re.M)
            or re.search(rb"^(?:new file mode|deleted file mode) (?!100644$)", payload, re.M)):
        raise PatchAdmissionError("file-mode transitions are not supported")
    try:
        parsed = _run_process(
            ["git", "apply", "--numstat", "-z"],
            input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout_seconds, check=False,
            env={
                "PATH": os.environ.get("PATH", ""), "HOME": os.devnull,
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat",
            },
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PatchAdmissionError(f"patch path preflight unavailable or timed out: {exc}") from exc
    if parsed.returncode:
        raise PatchAdmissionError(
            "patch path preflight rejected malformed or unsupported patch: "
            + parsed.stderr.decode("utf-8", errors="replace")[-1500:]
        )
    paths: list[str] = []
    for record in parsed.stdout.split(b"\x00"):
        if not record:
            continue
        fields = record.split(b"\t", 2)
        if len(fields) != 3 or not fields[2]:
            raise PatchAdmissionError("Git returned an ambiguous patch path inventory")
        try:
            path = fields[2].decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise PatchAdmissionError("patch paths must be valid UTF-8") from exc
        paths.append(safe_relative_path(path))
    if not paths:
        raise PatchAdmissionError("patch contains no recognized file paths")
    return paths


def _validate_path_inventory_collisions(paths: list[str]) -> None:
    """Reject portable-name aliases and file/directory prefix collisions.

    Exact repeated paths across an ordered patch series are valid; distinct
    paths that collapse under Unicode NFC + case-folding are not. A path may
    not also be the parent directory of another changed path.
    """
    unique_paths = sorted(set(paths))
    canonical_to_original: dict[str, str] = {}
    canonical_paths: list[tuple[str, str]] = []
    for path in unique_paths:
        safe_relative_path(path)
        canonical = unicodedata.normalize("NFC", path).casefold()
        previous = canonical_to_original.get(canonical)
        if previous is not None and previous != path:
            raise PatchAdmissionError(
                f"path inventory contains a case/Unicode-folding collision: {previous!r} and {path!r}"
            )
        canonical_to_original[canonical] = path
        canonical_paths.append((canonical, path))

    canonical_paths.sort()
    for index, (canonical, path) in enumerate(canonical_paths[:-1]):
        next_canonical, next_path = canonical_paths[index + 1]
        if next_canonical.startswith(canonical.rstrip("/") + "/"):
            raise PatchAdmissionError(
                f"path inventory contains a file/directory collision: {path!r} and {next_path!r}"
            )


def _path_matches_prefix(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix.rstrip("/") + "/")

def _apply_patch_sequence_unchecked(
    source_repository: Path,
    artifact_root: Path,
    patches: list[dict[str, Any]],
    base_commit: str,
    allowed_paths: list[str],
    max_artifact_bytes: int = 8 * 1024 * 1024,
    timeout_seconds: int = 60,
    expected_tree: str | None = None,
    denied_paths: list[str] | None = None,
    max_files: int | None = None,
) -> dict[str, Any]:
    """Apply digest-pinned patches in order to a fresh temporary clone.

    This is a local execution primitive, not VM qualification. It never commits
    or updates refs. Any failure stops the sequence immediately. A caller must
    not interpret a result as qualified for privileged/hosted execution.
    """
    source = Path(source_repository).resolve(strict=True)
    artifacts = Path(artifact_root).resolve(strict=True)
    if not source.is_dir() or not (source / ".git").exists():
        raise PatchAdmissionError("source_repository must be a Git working repository")
    if not artifacts.is_dir():
        raise PatchAdmissionError("artifact_root must be a directory")
    if not isinstance(base_commit, str) or not re.fullmatch(r"[0-9a-fA-F]{40,64}", base_commit):
        raise PatchAdmissionError("base_commit must be a full Git object ID")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 600:
        raise PatchAdmissionError("timeout_seconds must be between 1 and 600")
    allow = [safe_relative_path(p) for p in allowed_paths]
    if not isinstance(patches, list) or not patches:
        raise PatchAdmissionError("patches must be a non-empty list")
    if (not isinstance(expected_tree, str)
            or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", expected_tree)):
        raise PatchAdmissionError("expected_tree must be a full lowercase Git tree object ID")

    denied = [safe_relative_path(p) for p in (denied_paths or [])]
    if max_files is not None and (type(max_files) is not int or max_files < 1):
        raise PatchAdmissionError("max_files must be a positive integer")
    # Admit and parse every patch before creating any workspace. The exact
    # verified bytes retained here are the bytes later snapshotted for Git.
    preadmitted: list[tuple[dict[str, Any], bytes]] = []
    inventory: set[str] = set()
    for descriptor in patches:
        if not isinstance(descriptor, dict):
            raise PatchAdmissionError("patch descriptors must be objects")
        admitted, payload = read_verified_artifact(
            artifacts, descriptor.get("path"), descriptor.get("sha256"),
            descriptor.get("byte_length"), max_artifact_bytes,
        )
        for path in _patch_path_inventory(payload, timeout_seconds):
            if not any(_path_matches_prefix(path, prefix) for prefix in allow):
                raise PatchAdmissionError(f"preflight path is outside the allowlist: {path}")
            if any(_path_matches_prefix(path, prefix) for prefix in denied):
                raise PatchAdmissionError(f"preflight path is denied: {path}")
            inventory.add(path)
            if max_files is not None and len(inventory) > max_files:
                raise PatchAdmissionError("preflight path inventory exceeds max_files")
        preadmitted.append((admitted, payload))

    _validate_path_inventory_collisions(list(inventory))
    before = _source_fingerprint(source)
    if before["status"]:
        raise PatchAdmissionError("source repository must be clean before isolated application")
    _git(source, "cat-file", "-e", f"{base_commit}^{{commit}}")
    base_tree = _git(source, "rev-parse", f"{base_commit}^{{tree}}")
    if len(expected_tree) != len(base_tree):
        raise PatchAdmissionError("expected_tree object format does not match the source repository")
    parent = Path(tempfile.mkdtemp(prefix="avpae-"))
    workspace = parent / "workspace"
    marker = parent / ".avpae-owner"
    owner = str(uuid.uuid4())
    marker.write_text(json.dumps({"engine": "AVPAE", "owner": owner}), encoding="utf-8")
    applied: list[dict[str, Any]] = []
    outcome = "blocked"
    error = None
    resulting_tree = None
    changed_paths: list[str] = []
    cleanup = "pending"
    try:
        _git(source, "clone", "--no-hardlinks", "--no-checkout", "--", str(source), str(workspace),
             timeout=timeout_seconds)
        _git(workspace, "checkout", "--detach", base_commit, timeout=timeout_seconds)
        if _git(workspace, "rev-parse", "HEAD") != base_commit:
            raise PatchAdmissionError("isolated workspace did not resolve to the exact requested base")
        if _git(workspace, "rev-parse", "HEAD^{tree}") != base_tree:
            raise PatchAdmissionError("isolated workspace base tree mismatch")

        for index, (admitted, verified_bytes) in enumerate(preadmitted):
            # Git consumes only the engine-owned snapshot, never the mutable
            # caller-controlled artifact path that was opened for verification.
            patch_path = _write_verified_snapshot(parent, verified_bytes, index)
            # Reject mode changes that introduce symlinks or gitlinks. More
            # elaborate mode transitions require a separately reviewed contract.
            raw = verified_bytes
            if re.search(rb"^(?:new file mode|old mode|new mode) (?:120000|160000)$", raw, re.M):
                raise PatchAdmissionError("symlink and gitlink patch modes are not supported")
            check = _run_process(
                ["git", "-C", str(workspace), "apply", "--index", "--binary", "--check", "--", str(patch_path)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=timeout_seconds, env={
                    "PATH": os.environ.get("PATH", ""), "HOME": os.devnull,
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat",
                }, check=False,
            )
            if check.returncode:
                outcome = "conflict"
                raise PatchAdmissionError(f"patch {index} failed applicability check: {check.stderr.decode(errors='replace')[-1500:]}")
            applied_run = _run_process(
                ["git", "-C", str(workspace), "apply", "--index", "--binary", "--", str(patch_path)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=timeout_seconds, env={
                    "PATH": os.environ.get("PATH", ""), "HOME": os.devnull,
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat",
                }, check=False,
            )
            if applied_run.returncode:
                outcome = "partial" if applied else "conflict"
                raise PatchAdmissionError(f"patch {index} application failed: {applied_run.stderr.decode(errors='replace')[-1500:]}")
            applied.append({"sequence": index, **admitted})

        names = _git(workspace, "diff", "--cached", "--name-only", "-z").split("\x00")
        changed_paths = sorted(p for p in names if p)
        for path in changed_paths:
            safe_relative_path(path)
            if not any(path == prefix or path.startswith(prefix.rstrip("/") + "/") for prefix in allow):
                raise PatchAdmissionError(f"result contains out-of-scope path: {path}")
        if _git(workspace, "diff-files", "--quiet", "--") != "":
            raise PatchAdmissionError("worktree differs from the applied index")
        untracked = _git(workspace, "ls-files", "--others", "--exclude-standard", "-z")
        if untracked:
            raise PatchAdmissionError("unexpected untracked files appeared in isolated workspace")
        resulting_tree = _git(workspace, "write-tree")
        if resulting_tree != expected_tree:
            raise PatchAdmissionError("resulting tree does not match the required expected_tree postcondition")
        if _source_fingerprint(source) != before:
            raise PatchAdmissionError("source repository changed during isolated application")
        outcome = "applied_verified"
    except (PatchAdmissionError, subprocess.TimeoutExpired, OSError) as exc:
        error = str(exc)
        if outcome not in ("conflict", "partial"):
            outcome = "blocked"
    finally:
        try:
            owner_data = json.loads(marker.read_text(encoding="utf-8"))
            if owner_data != {"engine": "AVPAE", "owner": owner} or marker.parent != parent:
                raise PatchAdmissionError("temporary workspace ownership marker mismatch")
            shutil.rmtree(parent)
            cleanup = "complete"
        except Exception as exc:
            cleanup = "failed"
            if error is None:
                error = f"cleanup failed: {exc}"
            outcome = "partial" if applied else "inconclusive"

    source_unchanged = _source_fingerprint(source) == before
    if not source_unchanged and outcome == "applied_verified":
        outcome = "inconclusive"
        error = "source repository invariance could not be verified after cleanup"
    return {
        "outcome": outcome,
        "base_commit": base_commit,
        "base_tree": base_tree,
        "patches_applied": applied,
        "resulting_tree": resulting_tree,
        "changed_paths": changed_paths,
        "source_repository_unchanged": source_unchanged,
        "cleanup": cleanup,
        "provider_mutations": 0,
        "error": error,
        "qualification": "local-only; disposable VM qualification not established",
    }



def _evidence_digest_payload(record: dict[str, Any]) -> bytes:
    """Canonicalize evidence without its self-referential digest field."""
    import copy

    if not isinstance(record, dict):
        raise PatchAdmissionError("evidence record must be an object")
    unsigned = copy.deepcopy(record)
    provenance = unsigned.get("provenance")
    if not isinstance(provenance, dict):
        raise PatchAdmissionError("evidence provenance must be an object")
    provenance.pop("evidence_digest_sha256", None)
    try:
        return json.dumps(
            unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise PatchAdmissionError(f"evidence is not canonical JSON data: {exc}") from exc


def _validate_evidence_record(record: dict[str, Any]) -> None:
    """Validate the complete v1 evidence contract using the checked-in schema."""
    try:
        import jsonschema
        schema_path = Path(__file__).resolve().parents[1] / "schemas" / (
            "agnostic-verified-patch-application-evidence.schema.json"
        )
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator(
            schema, format_checker=jsonschema.FormatChecker()
        ).validate(record)
    except ImportError as exc:
        raise PatchAdmissionError("JSON Schema validator unavailable; evidence rejected") from exc
    except Exception as exc:
        raise PatchAdmissionError(f"evidence schema validation failed: {exc}") from exc


def seal_evidence_record(record: dict[str, Any]) -> dict[str, Any]:
    """Return a detached, schema-validated v1 evidence record with a SHA-256 seal.

    The digest covers the complete record except the digest field itself.
    This is deterministic integrity checking, not a digital signature or proof
    of who produced the evidence.
    """
    import copy

    sealed = copy.deepcopy(record)
    _validate_evidence_record(sealed)
    digest = hashlib.sha256(_evidence_digest_payload(sealed)).hexdigest()
    sealed["provenance"]["evidence_digest_sha256"] = digest
    _validate_evidence_record(sealed)
    return sealed


def verify_evidence_record(record: dict[str, Any]) -> bool:
    """Validate v1 evidence and verify its canonical SHA-256 integrity seal."""
    import copy

    if not isinstance(record, dict):
        raise PatchAdmissionError("evidence record must be an object")
    candidate = copy.deepcopy(record)
    provenance = candidate.get("provenance")
    if not isinstance(provenance, dict):
        raise PatchAdmissionError("evidence provenance must be an object")
    supplied = provenance.get("evidence_digest_sha256")
    if not isinstance(supplied, str) or not _HEX_SHA256.fullmatch(supplied):
        raise PatchAdmissionError("evidence digest is missing or malformed")
    expected = hashlib.sha256(_evidence_digest_payload(candidate)).hexdigest()
    if supplied != expected:
        raise PatchAdmissionError("evidence digest mismatch")
    _validate_evidence_record(candidate)
    return True


def _canonical_request_digest(request: dict[str, Any]) -> str:
    """Hash the complete operation request, excluding its authorization envelope."""
    if not isinstance(request, dict):
        raise PatchAdmissionError("request must be an object")
    unsigned = {key: value for key, value in request.items() if key != "authorization"}
    encoded = json.dumps(
        unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def apply_patch_sequence(
    request: dict[str, Any],
    source_repository: Path,
    artifact_root: Path,
    source_repository_identity: str,
    authorization_verifier: Any,
) -> dict[str, Any]:
    """Validate a v1 request and resolve its exact #1011 decision before execution.

    The injected verifier is the only authority adapter. It must resolve the
    decision against #1011 and return the literal boolean True for this exact
    operation context. Missing, stale, mismatched, or unverifiable decisions
    fail closed. No default/allow-all verifier exists.
    """
    if not isinstance(request, dict):
        raise PatchAdmissionError("request must be an object")
    try:
        import jsonschema
        schema_path = Path(__file__).resolve().parents[1] / "schemas" / (
            "agnostic-verified-patch-application-request.schema.json"
        )
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator(
            schema, format_checker=jsonschema.FormatChecker()
        ).validate(request)
    except ImportError as exc:
        raise PatchAdmissionError("JSON Schema validator unavailable; request rejected") from exc
    except Exception as exc:
        raise PatchAdmissionError(f"request schema validation failed: {exc}") from exc

    if request.get("mode") != "apply_local":
        raise PatchAdmissionError("only apply_local is implemented by this executor entrypoint")
    workspace = request["workspace"]
    if workspace.get("workspace_kind") != "isolated-copy" or workspace.get("disposable") is not True:
        raise PatchAdmissionError("executor requires a disposable isolated-copy workspace")
    if (not isinstance(source_repository_identity, str)
            or not source_repository_identity
            or workspace.get("repository_identity") != source_repository_identity):
        raise PatchAdmissionError("request repository identity does not match the trusted source identity")

    source = Path(source_repository).resolve(strict=True)
    actual_base = _git(source, "rev-parse", "--verify", "HEAD")
    requested_base = request["base"]["commit_oid"]
    if actual_base != requested_base:
        raise PatchAdmissionError("request base commit does not match the source repository HEAD")
    actual_tree = _git(source, "rev-parse", "HEAD^{tree}")
    if actual_tree != request["base"]["tree_oid"]:
        raise PatchAdmissionError("request base tree does not match the source repository")
    actual_format = _git(source, "rev-parse", "--show-object-format")
    if actual_format != request["base"]["object_format"]:
        raise PatchAdmissionError("request Git object format does not match the source repository")

    patches = request["patches"]
    if len(patches) > 256:
        raise PatchAdmissionError("patch set exceeds the executor's 256-artifact limit")
    sequences = [item["sequence"] for item in patches]
    if sequences != list(range(len(patches))):
        raise PatchAdmissionError("patch sequence must be contiguous and ordered from zero")
    normalized_patches = []
    total_bytes = 0
    limits = request["resource_limits"]
    max_patch_bytes = limits["max_patch_bytes"]
    max_total_bytes = limits["max_total_bytes"]
    max_files = limits["max_files"]
    timeout_seconds = limits["timeout_seconds"]
    if (type(max_patch_bytes) is not int or not 1 <= max_patch_bytes <= 64 * 1024 * 1024
            or type(max_total_bytes) is not int or not 1 <= max_total_bytes <= 256 * 1024 * 1024
            or type(max_files) is not int or not 1 <= max_files <= 10000
            or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 600):
        raise PatchAdmissionError("request resource limits exceed the executor's qualified bounds")
    for item in patches:
        artifact_id = safe_relative_path(item["artifact_id"])
        length = item["byte_length"]
        if type(length) is not int or not 1 <= length <= max_patch_bytes:
            raise PatchAdmissionError("patch byte_length exceeds the request's per-artifact limit")
        total_bytes += length
        if total_bytes > max_total_bytes:
            raise PatchAdmissionError("patch set exceeds max_total_bytes")
        normalized_patches.append({
            "path": artifact_id,
            "sha256": item["sha256"],
            "byte_length": length,
        })

    scope = request["path_scope"]
    allowed_paths = [safe_relative_path(path) for path in scope["allow"]]
    denied_paths = [safe_relative_path(path) for path in scope["deny"]]
    if not allowed_paths:
        raise PatchAdmissionError("path_scope.allow must contain at least one path prefix")
    unsupported_postconditions = [
        item["kind"] for item in request["postconditions"]
        if item["kind"] != "expected-tree-oid"
    ]
    if unsupported_postconditions:
        raise PatchAdmissionError(
            "unsupported postconditions: " + ", ".join(unsupported_postconditions)
        )
    expected_trees = [
        item["value"] for item in request["postconditions"]
        if item["kind"] == "expected-tree-oid"
    ]
    if len(expected_trees) != 1:
        raise PatchAdmissionError("exactly one expected-tree-oid postcondition is required")
    expected_tree = expected_trees[0]
    resolved_artifact_root = Path(artifact_root).resolve(strict=True)
    if not resolved_artifact_root.is_dir():
        raise PatchAdmissionError("artifact_root must resolve to a directory")

    authorization = request["authorization"]
    digest = _canonical_request_digest(request)
    if authorization["operation_digest_sha256"] != digest:
        raise PatchAdmissionError("authorization operation digest does not match the request")
    try:
        expires_at = datetime.datetime.fromisoformat(
            authorization["expires_at"].replace("Z", "+00:00")
        )
    except (TypeError, ValueError) as exc:
        raise PatchAdmissionError("authorization expiry is invalid") from exc
    if expires_at.tzinfo is None or expires_at <= datetime.datetime.now(datetime.timezone.utc):
        raise PatchAdmissionError("authorization decision is expired or has no timezone")
    if not callable(authorization_verifier):
        raise PatchAdmissionError("an #1011 authorization verifier is required")
    operation_context = {
        "operation_id": request["operation_id"],
        "operation_digest_sha256": digest,
        "repository_identity": source_repository_identity,
        "artifact_root": str(resolved_artifact_root),
        "base_commit_oid": requested_base,
        "base_tree_oid": actual_tree,
        "patches": normalized_patches,
        "path_scope": {"allow": allowed_paths, "deny": denied_paths},
        "mode": "apply_local",
        "expires_at": authorization["expires_at"],
    }
    try:
        decision_valid = authorization_verifier(authorization, operation_context)
    except Exception as exc:
        raise PatchAdmissionError(f"#1011 authorization resolution failed: {exc}") from exc
    if decision_valid is not True:
        raise PatchAdmissionError("#1011 did not authorize this exact local operation")

    result = _apply_patch_sequence_unchecked(
        source, resolved_artifact_root, normalized_patches, requested_base,
        allowed_paths, max_artifact_bytes=max_patch_bytes,
        timeout_seconds=timeout_seconds, expected_tree=expected_tree,
        denied_paths=denied_paths, max_files=max_files,
    )
    # Keep post-application verification as defense in depth for executor
    # implementations and test doubles; preflight is not a replacement for
    # checking the actual resulting tree inventory.
    changed_paths = result.get("changed_paths", [])
    denied_result_paths = [
        path for path in changed_paths
        if any(_path_matches_prefix(path, prefix) for prefix in denied_paths)
    ]
    if denied_result_paths:
        result["outcome"] = "blocked"
        result["error"] = "result contains denied paths: " + ", ".join(denied_result_paths)
    if len(changed_paths) > max_files:
        result["outcome"] = "blocked"
        result["error"] = "result exceeds max_files"
    result["authorization"] = {
        "decision_id": authorization["decision_id"],
        "operation_digest_sha256": digest,
        "resolved": True,
    }
    return result
