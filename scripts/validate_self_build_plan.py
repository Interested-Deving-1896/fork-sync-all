#!/usr/bin/env python3
"""Validate a generated self-build plan against the committed JSON Schema."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
try:
    import jsonschema
except ImportError:
    print("self-build-schema: install jsonschema==4.25.1", file=sys.stderr)
    raise SystemExit(2)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path); parser.add_argument("schema",type=Path)
    args=parser.parse_args(argv)
    try:
        plan=json.loads(args.plan.read_text(encoding="utf-8"))
        schema=json.loads(args.schema.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        validator=jsonschema.Draft202012Validator(schema,format_checker=jsonschema.FormatChecker())
        errors=sorted(validator.iter_errors(plan),key=lambda e:list(map(str,e.absolute_path)))
        if errors:
            for error in errors: print(f"ERROR: {'/'.join(map(str,error.absolute_path))}: {error.message}",file=sys.stderr)
            return 1
    except (OSError,json.JSONDecodeError,jsonschema.SchemaError) as exc:
        print(f"self-build-schema: {exc}",file=sys.stderr); return 2
    print("self-build-schema: OK"); return 0

if __name__=="__main__": raise SystemExit(main())
