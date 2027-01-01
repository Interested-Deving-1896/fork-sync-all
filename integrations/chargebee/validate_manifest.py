#!/usr/bin/env python3
"""Validate the conservative FSA Chargebee manifest without network access."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path


SECRET_MARKERS = ("sk_", "api_key", "api-key", "password=", "secret=")


def validate(data: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["manifest must be a JSON object"]
    required = {"schema_version", "provider", "environment", "api", "capabilities", "security"}
    missing = sorted(required - data.keys())
    if missing:
        return [f"missing top-level fields: {', '.join(missing)}"]
    if data.get("schema_version") != "1.0.0":
        errors.append("unsupported schema_version")

    provider = data.get("provider")
    if not isinstance(provider, dict) or provider.get("provider_id") != "chargebee":
        errors.append("provider.provider_id must be chargebee")
    elif provider.get("provider_type") != "billing_subscription" or provider.get("upstream") != "https://github.com/chargebee":
        errors.append("provider type or upstream identity is not canonical")

    env = data.get("environment")
    if not isinstance(env, dict):
        errors.append("environment must be an object")
    else:
        if env.get("mode") not in {"test", "live"}:
            errors.append("environment.mode must be test or live")
        if env.get("region") not in {"us", "eu", "au", "other"}:
            errors.append("environment.region is unsupported")
        site = env.get("site_name")
        if not isinstance(site, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,50}", site):
            errors.append("environment.site_name is invalid")
        ref = env.get("secret_ref")
        if not isinstance(ref, str) or not re.match(r"^(vault|op|aws-secretsmanager|azure-keyvault|gcp-secretmanager)://", ref):
            errors.append("environment.secret_ref must be a supported secret-manager reference")

    api = data.get("api")
    if not isinstance(api, dict):
        errors.append("api must be an object")
    else:
        if api.get("api_version") not in {"v1", "v2"}:
            errors.append("api.api_version is unsupported")
        if api.get("product_catalog_version") not in {"v1", "v2", "not_applicable"}:
            errors.append("api.product_catalog_version is unsupported")
        if api.get("base_url_policy") != "derive_from_validated_site_and_region":
            errors.append("arbitrary API base URLs are prohibited")
        sdk = api.get("sdk")
        languages = {"node", "python", "php", "java", "ruby", "dotnet", "go", "raw_http"}
        if not isinstance(sdk, dict) or sdk.get("language") not in languages:
            errors.append("api.sdk language is unsupported")
        elif not isinstance(sdk.get("version_pin"), str) or not re.fullmatch(r"\\d+\\.\\d+\\.\\d+([+-][A-Za-z0-9.-]+)?", sdk["version_pin"]):
            errors.append("api.sdk.version_pin must be an exact semantic version")

    capabilities = data.get("capabilities")
    if not isinstance(capabilities, dict):
        errors.append("capabilities must be an object")
    else:
        for name in ("customers_read", "catalog_read", "subscriptions_read", "invoices_read", "events_read"):
            if not isinstance(capabilities.get(name), bool):
                errors.append(f"capabilities.{name} must be boolean")
        if capabilities.get("checkout") is not False:
            errors.append("checkout must remain disabled in the qualification phase")
        if capabilities.get("mutations") is not False:
            errors.append("mutations must remain disabled in the qualification phase")

    security = data.get("security")
    if not isinstance(security, dict):
        errors.append("security must be an object")
    else:
        for name in ("credential_material_committed", "client_side_secret_exposure", "network_access_enabled"):
            if security.get(name) is not False:
                errors.append(f"security.{name} must be false")

    serialized = json.dumps(data, sort_keys=True).lower()
    if any(marker in serialized for marker in SECRET_MARKERS):
        errors.append("possible credential material or secret-like value found")
    return errors


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"usage: {Path(argv[0]).name} MANIFEST.json", file=sys.stderr)
        return 2
    path = Path(argv[1])
    try:
        raw = path.read_bytes()
        data = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"invalid manifest: {exc}", file=sys.stderr)
        return 2
    errors = validate(data)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"valid offline Chargebee manifest sha256={hashlib.sha256(raw).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
