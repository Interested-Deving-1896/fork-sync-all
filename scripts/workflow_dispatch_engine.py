#!/usr/bin/env python3
"""Provider-neutral, policy-first workflow dispatch engine core.

The module deliberately contains no provider HTTP client. Provider adapters are
injected and must implement the small protocol below. Catalog operations are
read-only. Dispatch is dry-run by default and requires explicit authorization.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

ENGINE_VERSION = "0.1.0"
SECRET_KEY = re.compile(r"(token|secret|password|credential|private.?key|authorization)", re.I)
SAFE_ID = re.compile(r"^[A-Za-z0-9_.:/-]{1,200}$")


class DispatchError(ValueError):
    """A request failed validation or policy."""


@dataclass(frozen=True)
class WorkflowInput:
    name: str
    required: bool = False
    input_type: str = "string"
    default: Any = None
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class WorkflowDescriptor:
    provider: str
    repository: str
    workflow_id: str
    name: str
    source: str
    dispatchable: bool
    triggers: tuple[str, ...] = ()
    inputs: tuple[WorkflowInput, ...] = ()
    default_ref: str | None = None
    protected: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for field_name in ("provider", "repository", "workflow_id", "name", "source"):
            if not getattr(self, field_name) or not isinstance(getattr(self, field_name), str):
                raise DispatchError(f"workflow descriptor requires {field_name}")
        if not SAFE_ID.fullmatch(self.workflow_id):
            raise DispatchError("workflow_id contains unsupported characters")
        names = [item.name for item in self.inputs]
        if len(names) != len(set(names)):
            raise DispatchError("workflow input names must be unique")


class WorkflowProvider(Protocol):
    """Provider adapter contract; implementations own provider-specific APIs."""

    def list_workflows(self, repository: str) -> list[WorkflowDescriptor]: ...
    def dispatch(self, workflow: WorkflowDescriptor, ref: str, inputs: dict[str, Any],
                 request_id: str) -> dict[str, Any]: ...
    def get_run(self, repository: str, run_id: str) -> dict[str, Any] | None: ...


@dataclass(frozen=True)
class DispatchPolicy:
    allowed_providers: tuple[str, ...] = ("github",)
    allowed_repositories: tuple[str, ...] = ()
    allowed_refs: tuple[str, ...] = ("main",)
    require_explicit_authorization: bool = True
    require_high_impact_confirmation: bool = True


def redact(value: Any, key: str = "") -> Any:
    """Recursively redact secret-like fields before logging or returning data."""
    if SECRET_KEY.search(key):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(k): redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, tuple):
        return [redact(item) for item in value]
    return value


def _request_fingerprint(repository: str, workflow_id: str, ref: str,
                         inputs: dict[str, Any]) -> str:
    normalized = json.dumps(
        {"repository": repository, "workflow_id": workflow_id, "ref": ref,
         "inputs": inputs}, sort_keys=True, separators=(",", ":"), default=str,
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class WorkflowDispatchEngine:
    """Policy boundary around provider adapters; never retries ambiguous dispatches."""

    def __init__(self, providers: dict[str, WorkflowProvider],
                 policy: DispatchPolicy | None = None) -> None:
        self.providers = dict(providers)
        self.policy = policy or DispatchPolicy()
        self._requests: dict[str, dict[str, Any]] = {}

    def catalog(self, provider: str, repository: str) -> list[dict[str, Any]]:
        """Return a read-only, normalized catalog; this method never dispatches."""
        adapter = self._provider(provider)
        if self.policy.allowed_repositories and repository not in self.policy.allowed_repositories:
            raise DispatchError("repository is outside the configured allowlist")
        workflows = adapter.list_workflows(repository)
        return [self._descriptor_dict(item) for item in workflows]

    def inspect(self, provider: str, repository: str, workflow_id: str) -> dict[str, Any]:
        matches = [item for item in self.catalog(provider, repository)
                   if item["workflow_id"] == workflow_id]
        if len(matches) != 1:
            raise DispatchError("workflow is unknown or ambiguous")
        return matches[0]

    def plan(self, provider: str, repository: str, workflow_id: str,
             ref: str, inputs: dict[str, Any] | None = None) -> dict[str, Any]:
        """Validate and return a non-mutating plan."""
        workflow = self._resolve(provider, repository, workflow_id)
        normalized = self._validate(workflow, ref, inputs or {})
        fingerprint = _request_fingerprint(repository, workflow_id, ref, normalized)
        return {
            "engine_version": ENGINE_VERSION, "state": "planned", "dry_run": True,
            "provider": provider, "repository": repository, "workflow_id": workflow_id,
            "ref": ref, "inputs": redact(normalized), "request_fingerprint": fingerprint,
            "dispatch_performed": False,
        }

    def dispatch(self, provider: str, repository: str, workflow_id: str, ref: str,
                 inputs: dict[str, Any] | None = None, *, authorized: bool = False,
                 confirmation: str | None = None, dry_run: bool = True,
                 request_id: str | None = None) -> dict[str, Any]:
        """Dispatch only when explicitly authorized; dry-run is the safe default.

        An accepted provider response is reported as dispatch_accepted, never as
        a confirmed run. Ambiguous responses are recorded and are not retried.
        """
        workflow = self._resolve(provider, repository, workflow_id)
        normalized = self._validate(workflow, ref, inputs or {})
        fingerprint = _request_fingerprint(repository, workflow_id, ref, normalized)
        if dry_run:
            return {
                "engine_version": ENGINE_VERSION, "state": "planned", "dry_run": True,
                "dispatch_performed": False, "request_fingerprint": fingerprint,
                "provider": provider, "repository": repository, "workflow_id": workflow_id,
                "ref": ref, "inputs": redact(normalized),
            }
        if self.policy.require_explicit_authorization and authorized is not True:
            raise DispatchError("explicit dispatch authorization is required")
        if workflow.protected and self.policy.require_high_impact_confirmation:
            expected = f"DISPATCH {repository} {workflow_id} {ref}"
            if confirmation != expected:
                raise DispatchError("protected workflow requires exact confirmation: " + expected)
        if not request_id or not SAFE_ID.fullmatch(request_id):
            raise DispatchError("a caller-supplied safe request_id is required")
        if request_id in self._requests:
            previous = self._requests[request_id]
            if previous["request_fingerprint"] != fingerprint:
                raise DispatchError("request_id was already used for a different request")
            raise DispatchError("duplicate request_id; refusing a second dispatch")
        adapter = self._provider(provider)
        self._requests[request_id] = {
            "request_fingerprint": fingerprint, "state": "dispatching",
            "provider": provider, "repository": repository, "workflow_id": workflow_id,
        }
        try:
            response = adapter.dispatch(workflow, ref, normalized, request_id)
        except Exception:
            # Do not automatically replay: the provider may have accepted the request.
            self._requests[request_id]["state"] = "ambiguous"
            raise
        if not isinstance(response, dict) or response.get("accepted") is not True:
            self._requests[request_id]["state"] = "rejected_or_ambiguous"
            raise DispatchError("provider did not confirm dispatch acceptance")
        run_id = response.get("run_id")
        state = "run_correlated" if run_id is not None else "dispatch_accepted"
        result = {
            "engine_version": ENGINE_VERSION, "state": state, "dry_run": False,
            "dispatch_performed": True, "request_id": request_id,
            "request_fingerprint": fingerprint, "provider": provider,
            "repository": repository, "workflow_id": workflow_id, "ref": ref,
            "provider_run_id": str(run_id) if run_id is not None else None,
            "run_url": response.get("run_url"),
            "provider_response": redact(response),
        }
        self._requests[request_id].update({"state": state, "provider_run_id": result["provider_run_id"]})
        return result

    def status(self, provider: str, repository: str, run_id: str) -> dict[str, Any]:
        """Read provider run status; no run is inferred from dispatch acceptance."""
        adapter = self._provider(provider)
        run = adapter.get_run(repository, run_id)
        if run is None:
            return {"provider": provider, "repository": repository, "run_id": run_id,
                    "state": "unknown"}
        return {"provider": provider, "repository": repository, "run_id": run_id,
                "state": "run_observed", "run": redact(run)}

    def _provider(self, provider: str) -> WorkflowProvider:
        if provider not in self.policy.allowed_providers:
            raise DispatchError(f"provider is not enabled by policy: {provider}")
        if provider not in self.providers:
            raise DispatchError(f"provider adapter is unavailable: {provider}")
        return self.providers[provider]

    def _resolve(self, provider: str, repository: str,
                 workflow_id: str) -> WorkflowDescriptor:
        if self.policy.allowed_repositories and repository not in self.policy.allowed_repositories:
            raise DispatchError("repository is outside the configured allowlist")
        matches = [item for item in self._provider(provider).list_workflows(repository)
                   if item.workflow_id == workflow_id and item.repository == repository]
        if len(matches) != 1:
            raise DispatchError("workflow is unknown or ambiguous")
        if matches[0].provider != provider:
            raise DispatchError("provider adapter returned a mismatched workflow provider")
        if not matches[0].dispatchable:
            raise DispatchError("workflow does not declare a supported dispatch trigger")
        return matches[0]

    def _validate(self, workflow: WorkflowDescriptor, ref: str,
                  inputs: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(ref, str) or not ref or any(ch.isspace() for ch in ref):
            raise DispatchError("ref must be a non-empty, whitespace-free string")
        if self.policy.allowed_refs and ref not in self.policy.allowed_refs:
            raise DispatchError("ref is outside the configured allowlist")
        if not isinstance(inputs, dict):
            raise DispatchError("inputs must be an object")
        schema = {item.name: item for item in workflow.inputs}
        unknown = set(inputs) - set(schema)
        if unknown:
            raise DispatchError("unsupported workflow inputs: " + ", ".join(sorted(unknown)))
        normalized: dict[str, Any] = {}
        for name, spec in schema.items():
            value = inputs.get(name, spec.default)
            if value is None:
                if spec.required:
                    raise DispatchError(f"required workflow input is missing: {name}")
                continue
            if spec.input_type == "boolean" and not isinstance(value, bool):
                raise DispatchError(f"workflow input {name} must be boolean")
            if spec.input_type == "number" and (isinstance(value, bool) or not isinstance(value, (int, float))):
                raise DispatchError(f"workflow input {name} must be numeric")
            if spec.input_type == "choice" and str(value) not in spec.choices:
                raise DispatchError(f"workflow input {name} is not an allowed choice")
            if spec.input_type == "string" and not isinstance(value, str):
                raise DispatchError(f"workflow input {name} must be a string")
            normalized[name] = value
        return normalized

    @staticmethod
    def _descriptor_dict(workflow: WorkflowDescriptor) -> dict[str, Any]:
        result = asdict(workflow)
        result["inputs"] = [
            {**asdict(item), "default": "[REDACTED]" if SECRET_KEY.search(item.name)
             and item.default is not None else redact(item.default)}
            for item in workflow.inputs
        ]
        return redact(result)
