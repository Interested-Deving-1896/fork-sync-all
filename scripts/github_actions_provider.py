#!/usr/bin/env python3
"""GitHub Actions adapter for the provider-neutral Workflow Dispatch Engine.

The adapter has no credential storage or network dependency. Callers inject a
transport that performs authenticated HTTP requests and returns decoded JSON
(or None for an empty response such as HTTP 204).
"""
from __future__ import annotations

import base64
import re
from typing import Any, Callable
from urllib.parse import quote

from workflow_dispatch_engine import DispatchError, WorkflowDescriptor, WorkflowInput

_REPOSITORY = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,99})$")


class GitHubActionsProvider:
    """GitHub Actions provider using an injected ``request`` transport.

    ``request(method, path, json_body=None)`` must raise on non-2xx responses
    and return decoded JSON for non-empty responses. Authentication headers,
    host validation, timeouts, and TLS policy belong to the injected transport.
    """

    def __init__(self, request: Callable[..., Any],
                 yaml_loader: Callable[[str], Any] | None = None):
        if not callable(request) or (yaml_loader is not None and not callable(yaml_loader)):
            raise TypeError("request transport and optional yaml_loader must be callable")
        self._request = request
        self._yaml_loader = yaml_loader or self._safe_yaml_load

    @staticmethod
    def _safe_yaml_load(source: str) -> Any:
        """Use PyYAML's safe loader for production workflow parsing."""
        try:
            import yaml
        except ImportError as exc:
            raise DispatchError("PyYAML is required to parse GitHub workflow files") from exc
        return yaml.safe_load(source)

    @staticmethod
    def _repo(repository: str) -> str:
        if not isinstance(repository, str) or not _REPOSITORY.fullmatch(repository):
            raise DispatchError("GitHub repository must be owner/name")
        return repository

    def list_workflows(self, repository: str) -> list[WorkflowDescriptor]:
        repository = self._repo(repository)
        # Follow REST pagination, with a hard bound against broken transports.
        workflow_items = []
        for page in range(1, 101):
            response = self._request(
                "GET", f"/repos/{repository}/actions/workflows?per_page=100&page={page}"
            )
            if not isinstance(response, dict) or not isinstance(response.get("workflows"), list):
                raise DispatchError("GitHub workflow listing returned an invalid response")
            page_items = response["workflows"]
            workflow_items.extend(page_items)
            if len(page_items) < 100:
                break
        else:
            raise DispatchError("GitHub workflow listing exceeded the 100-page safety limit")
        descriptors = []
        seen_ids = set()
        for item in workflow_items:
            if not isinstance(item, dict) or not item.get("path") or item.get("id") is None:
                continue
            path = item["path"]
            if (not isinstance(path, str) or not path.startswith(".github/workflows/")
                    or "\\" in path or any(part in {".", ".."} for part in path.split("/"))):
                continue
            workflow_id = str(item["id"])
            if workflow_id in seen_ids:
                raise DispatchError("GitHub workflow listing contains a duplicate workflow id")
            seen_ids.add(workflow_id)
            encoded_path = quote(path, safe="/")
            file_response = self._request("GET", f"/repos/{repository}/contents/{encoded_path}")
            if not isinstance(file_response, dict) or file_response.get("encoding") != "base64":
                raise DispatchError(f"GitHub workflow content unavailable for {path}")
            try:
                raw = base64.b64decode(file_response.get("content", ""), validate=False).decode("utf-8")
                document = self._yaml_loader(raw)
            except Exception as exc:
                raise DispatchError(f"unable to parse GitHub workflow definition: {path}") from exc
            if not isinstance(document, dict):
                raise DispatchError(f"workflow definition is not a YAML mapping: {path}")
            triggers = document.get("on", document.get(True, {}))
            if isinstance(triggers, str):
                trigger_names = (triggers,)
            elif isinstance(triggers, list):
                trigger_names = tuple(str(x) for x in triggers)
            elif isinstance(triggers, dict):
                trigger_names = tuple(str(x) for x in triggers)
            else:
                trigger_names = ()
            dispatch_config = triggers.get("workflow_dispatch", {}) if isinstance(triggers, dict) else {}
            declared_inputs = dispatch_config.get("inputs", {}) if isinstance(dispatch_config, dict) else {}
            if not isinstance(declared_inputs, dict):
                declared_inputs = {}
            inputs = []
            for name, spec in declared_inputs.items():
                spec = spec if isinstance(spec, dict) else {}
                input_type = str(spec.get("type", "string"))
                if input_type not in {"string", "boolean", "number", "choice", "environment"}:
                    input_type = "string"
                if input_type == "environment":
                    input_type = "string"
                choices = spec.get("options", ())
                if not isinstance(choices, (list, tuple)):
                    choices = ()
                inputs.append(WorkflowInput(
                    name=str(name), required=bool(spec.get("required", False)),
                    input_type=input_type, default=spec.get("default"),
                    choices=tuple(str(value) for value in choices),
                ))
            descriptors.append(WorkflowDescriptor(
                provider="github", repository=repository, workflow_id=workflow_id,
                name=str(item.get("name") or item.get("path") or workflow_id),
                source=path, dispatchable="workflow_dispatch" in trigger_names,
                triggers=trigger_names, inputs=tuple(inputs),
                default_ref=None,
                metadata={"html_url": item.get("html_url"), "state": item.get("state"),
                          "badge_url": item.get("badge_url")},
            ))
        return descriptors

    def dispatch(self, workflow: WorkflowDescriptor, ref: str,
                 inputs: dict[str, Any], request_id: str) -> dict[str, Any]:
        repository = self._repo(workflow.repository)
        if workflow.provider != "github":
            raise DispatchError("GitHub adapter cannot dispatch a non-GitHub workflow")
        if not workflow.dispatchable:
            raise DispatchError("workflow does not support workflow_dispatch")
        if not isinstance(ref, str) or not ref or any(ch.isspace() for ch in ref):
            raise DispatchError("GitHub dispatch ref is invalid")
        if not isinstance(inputs, dict):
            raise DispatchError("GitHub dispatch inputs must be an object")
        response = self._request(
            "POST", f"/repos/{repository}/actions/workflows/{workflow.workflow_id}/dispatches",
            json_body={"ref": ref, "inputs": inputs},
        )
        # GitHub's workflow_dispatch endpoint normally returns HTTP 204 with no
        # run identifier. The transport represents that as None or an empty dict.
        if response not in (None, {}):
            raise DispatchError("GitHub dispatch returned an unexpected response")
        return {"accepted": True, "run_id": None, "provider_request_id": request_id,
                "http_status": 204, "run_correlation": "pending"}

    def get_run(self, repository: str, run_id: str) -> dict[str, Any] | None:
        repository = self._repo(repository)
        if not isinstance(run_id, str) or not run_id.isdigit():
            raise DispatchError("GitHub Actions run_id must be numeric")
        response = self._request("GET", f"/repos/{repository}/actions/runs/{run_id}")
        if response is None:
            return None
        if not isinstance(response, dict):
            raise DispatchError("GitHub Actions run lookup returned an invalid response")
        if str(response.get("id")) != run_id:
            raise DispatchError("GitHub Actions run lookup returned a mismatched run")
        return {key: response.get(key) for key in
                ("id", "name", "display_title", "event", "status", "conclusion",
                 "html_url", "head_branch", "head_sha", "run_number")}
