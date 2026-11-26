#!/usr/bin/env python3
"""Offline provider-neutral prompt catalogue validator and preview renderer.

This tool never calls a model, retrieves repository context, or executes actions.
"""
from __future__ import annotations
import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

MAX_PROMPT_CHARS = 32768
ID_RE = re.compile(r"^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*$")
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z][A-Za-z0-9_]*)\s*\}\}")
TYPES = {"string", "integer", "number", "boolean", "enum"}

class PromptError(ValueError):
    pass

def valid_value(value: Any, kind: str) -> bool:
    if kind == "string":
        return isinstance(value, str)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return False
        try:
            return math.isfinite(value)
        except OverflowError:
            return False
    if kind == "boolean":
        return isinstance(value, bool)
    return False

def validate_registry(data: Any) -> dict[str, dict[str, Any]]:
    version = data.get("schema_version") if isinstance(data, dict) else None
    if not isinstance(data, dict) or isinstance(version, bool) or not isinstance(version, int) or version != 1:
        raise PromptError("registry must be an object with schema_version=1")
    prompts = data.get("prompts")
    if not isinstance(prompts, list):
        raise PromptError("registry prompts must be an array")
    index: dict[str, dict[str, Any]] = {}
    for i, prompt in enumerate(prompts):
        where = f"prompts[{i}]"
        if not isinstance(prompt, dict):
            raise PromptError(f"{where} must be an object")
        pid, version = prompt.get("id"), prompt.get("version")
        if not isinstance(pid, str) or not ID_RE.fullmatch(pid):
            raise PromptError(f"{where}.id is invalid")
        if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
            raise PromptError(f"{where}.version must be MAJOR.MINOR.PATCH")
        key = f"{pid}@{version}"
        if key in index:
            raise PromptError(f"duplicate prompt version: {key}")
        for field in ("name", "description", "category", "template"):
            if not isinstance(prompt.get(field), str) or not prompt[field].strip():
                raise PromptError(f"{where}.{field} must be a non-empty string")
        status = prompt.get("status")
        if not isinstance(status, str) or status not in {"active", "deprecated"}:
            raise PromptError(f"{where}.status must be active or deprecated")
        owner = prompt.get("owner")
        if not isinstance(owner, str) or not owner.strip():
            raise PromptError(f"{where}.owner must be a non-empty string")
        tags = prompt.get("tags")
        if not isinstance(tags, list) or not all(isinstance(tag, str) and tag.strip() for tag in tags):
            raise PromptError(f"{where}.tags must be an array of non-empty strings")
        if len(tags) != len(set(tags)):
            raise PromptError(f"{where}.tags must be unique")
        if len(prompt["template"]) > MAX_PROMPT_CHARS:
            raise PromptError(f"{key} template exceeds size limit")
        parameters = prompt.get("parameters")
        if not isinstance(parameters, list):
            raise PromptError(f"{where}.parameters must be an array")
        names: set[str] = set()
        for j, param in enumerate(parameters):
            pwhere = f"{where}.parameters[{j}]"
            if not isinstance(param, dict):
                raise PromptError(f"{pwhere} must be an object")
            name, kind = param.get("name"), param.get("type")
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
                raise PromptError(f"{pwhere}.name is invalid")
            if name in names:
                raise PromptError(f"{where} has duplicate parameter: {name}")
            names.add(name)
            if not isinstance(kind, str) or kind not in TYPES:
                raise PromptError(f"{pwhere}.type is unsupported")
            if "required" in param and not isinstance(param["required"], bool):
                raise PromptError(f"{pwhere}.required must be boolean")
            if kind == "enum":
                choices = param.get("enum")
                if not isinstance(choices, list) or not choices or not all(isinstance(x, str) and x for x in choices):
                    raise PromptError(f"{pwhere}.enum must be a non-empty string array")
                if len(choices) != len(set(choices)):
                    raise PromptError(f"{pwhere}.enum choices must be unique")
            elif "enum" in param:
                raise PromptError(f"{pwhere}.enum is only valid for enum parameters")
            if "default" in param:
                default = param["default"]
                if kind == "enum":
                    if default not in param["enum"]:
                        raise PromptError(f"{pwhere}.default is not an enum choice")
                elif not valid_value(default, kind):
                    raise PromptError(f"{pwhere}.default does not match type {kind}")
        unknown = set(PLACEHOLDER_RE.findall(prompt["template"])) - names
        if unknown:
            raise PromptError(f"{key} has unknown placeholders: {', '.join(sorted(unknown))}")
        index[key] = prompt
    return index

def render_catalogue(data: Any, prompt_id: str, version: str, params: Any) -> dict[str, Any]:
    prompt = validate_registry(data).get(f"{prompt_id}@{version}")
    if prompt is None:
        raise PromptError(f"unknown prompt ID/version: {prompt_id}@{version}")
    if prompt["status"] != "active":
        raise PromptError("prompt is not active")
    if not isinstance(params, dict):
        raise PromptError("parameters must be a JSON object")
    definitions = {p["name"]: p for p in prompt.get("parameters", [])}
    unknown = set(params) - set(definitions)
    if unknown:
        raise PromptError(f"unknown parameters: {', '.join(sorted(unknown))}")
    values: dict[str, str] = {}
    for name, definition in definitions.items():
        if name in params:
            value = params[name]
        elif "default" in definition:
            value = definition["default"]
        elif definition.get("required", False):
            raise PromptError(f"missing required parameter: {name}")
        else:
            continue
        kind = definition["type"]
        if kind == "enum":
            if not isinstance(value, str) or value not in definition["enum"]:
                raise PromptError(f"parameter {name} must be one of: {', '.join(definition['enum'])}")
        elif not valid_value(value, kind):
            raise PromptError(f"parameter {name} must have type {kind}")
        values[name] = ("true" if value else "false") if kind == "boolean" else str(value)
    text = PLACEHOLDER_RE.sub(lambda m: values.get(m.group(1), m.group(0)), prompt["template"])
    if PLACEHOLDER_RE.search(text):
        raise PromptError("rendered prompt contains unresolved placeholders")
    if not text.strip() or len(text) > MAX_PROMPT_CHARS:
        raise PromptError("rendered prompt is empty or exceeds size limit")
    return {"kind":"prompt_preview","source":{"type":"catalogue","id":prompt_id,"version":version},
            "prompt_text":text,"execution_requested":False,"authorization":"not_evaluated","backend":None}

def list_catalogue(data: Any, query: str = "", category: str | None = None) -> dict[str, Any]:
    if not isinstance(query, str) or (category is not None and not isinstance(category, str)):
        raise PromptError("catalogue query and category must be strings")
    prompts = validate_registry(data)
    needle = query.casefold().strip()
    items = []
    for key in sorted(prompts):
        prompt = prompts[key]
        if category and prompt["category"] != category:
            continue
        searchable = " ".join([
            prompt["id"], prompt["name"], prompt["description"], prompt["category"],
            prompt.get("owner", ""), " ".join(prompt.get("tags", []))
        ]).casefold()
        if needle and needle not in searchable:
            continue
        items.append({field: prompt[field] for field in
                      ("id", "version", "name", "description", "category", "owner", "tags", "status")})
    return {"kind": "prompt_catalogue", "prompts": items}


def render_ad_hoc(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise PromptError("ad-hoc prompt text must be non-empty")
    if len(text) > MAX_PROMPT_CHARS:
        raise PromptError(f"ad-hoc prompt exceeds {MAX_PROMPT_CHARS} characters")
    return {"kind":"prompt_preview","source":{"type":"ad_hoc"},"prompt_text":text,
            "execution_requested":False,"authorization":"not_evaluated","backend":None}

def load_json(path: str) -> Any:
    try:
        with Path(path).open(encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        raise PromptError(f"cannot read JSON input {path}: {exc}") from exc

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("--registry", required=True)
    render = sub.add_parser("render")
    render.add_argument("--registry", required=True)
    render.add_argument("--id", required=True)
    render.add_argument("--version", required=True)
    render.add_argument("--params", default="{}")
    listing = sub.add_parser("list", help="list or search predefined prompts")
    listing.add_argument("--registry", required=True)
    listing.add_argument("--query", default="")
    listing.add_argument("--category")
    adhoc = sub.add_parser("ad-hoc", help="preview ad-hoc text without execution")
    source = adhoc.add_mutually_exclusive_group(required=True)
    source.add_argument("--text")
    source.add_argument("--text-file")
    source.add_argument("--stdin", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            result = {"valid":True,"prompt_versions":sorted(validate_registry(load_json(args.registry)))}
        elif args.command == "list":
            result = list_catalogue(load_json(args.registry), args.query, args.category)
        elif args.command == "render":
            try:
                params = json.loads(args.params)
            except json.JSONDecodeError as exc:
                raise PromptError(f"invalid --params JSON: {exc}") from exc
            result = render_catalogue(load_json(args.registry), args.id, args.version, params)
        else:
            if args.stdin:
                prompt_text = sys.stdin.read()
            elif args.text_file:
                try:
                    prompt_text = Path(args.text_file).read_text(encoding="utf-8")
                except OSError as exc:
                    raise PromptError(f"cannot read ad-hoc prompt file: {exc}") from exc
            else:
                prompt_text = args.text
            result = render_ad_hoc(prompt_text)
    except PromptError as exc:
        print(f"prompt-engine: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
