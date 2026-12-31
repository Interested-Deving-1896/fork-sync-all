#!/usr/bin/env python3
"""Create a read-only, manifest-driven documentation migration plan."""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

TEXT_SUFFIXES={".md",".markdown",".rst",".adoc",".asciidoc",".html",".htm",".txt"}
MAX_BYTES=1_048_576

def validate_manifest(data: Any) -> list[str]:
    errors=[]
    if not isinstance(data,dict): return ["manifest root must be a JSON object"]
    for key in ("schema_version","migration_id","source_revision","files","mappings"):
        if key not in data: errors.append(f"missing required field '{key}'")
    if data.get("schema_version")!="1.0": errors.append("schema_version must be '1.0'")
    if not isinstance(data.get("migration_id"),str) or not data.get("migration_id","").strip(): errors.append("migration_id must be a non-empty string")
    revision=data.get("source_revision")
    if not isinstance(revision,str) or len(revision)!=40 or any(c not in "0123456789abcdefABCDEF" for c in revision): errors.append("source_revision must be a full 40-character commit SHA")
    files=data.get("files")
    if not isinstance(files,list) or not files: errors.append("files must be a non-empty list of repository-relative paths")
    else:
        for item in files:
            if not isinstance(item,str) or not item or Path(item).is_absolute() or ".." in Path(item).parts: errors.append(f"unsafe file path in files: {item!r}")
            elif Path(item).suffix.lower() not in TEXT_SUFFIXES: errors.append(f"unsupported documentation file type: {item}")
    mappings=data.get("mappings")
    if not isinstance(mappings,list): errors.append("mappings must be a list")
    else:
        seen=set()
        for index,mapping in enumerate(mappings):
            if not isinstance(mapping,dict) or not all(isinstance(mapping.get(k),str) and mapping[k] for k in ("from","to","classification")):
                errors.append(f"mappings[{index}] requires non-empty from, to and classification strings"); continue
            if mapping["from"]==mapping["to"]: errors.append(f"mappings[{index}] has identical from and to values")
            if mapping["from"] in seen: errors.append(f"duplicate mapping source: {mapping['from']}")
            seen.add(mapping["from"])
    return errors

def _fence_marker(line):
    """Return (character, length, trailing text) for a fenced block delimiter."""
    match=re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$",line.rstrip("\r\n"))
    if not match: return None
    marker=match.group(1); info=match.group(2)
    if marker[0]=="`" and "`" in info: return None
    return marker[0],len(marker),info.strip()

def transform_text(text,mappings):
    output=[]; changed=[]; fence=None
    for line_number,line in enumerate(text.splitlines(keepends=True),1):
        marker=_fence_marker(line)
        if fence is not None:
            if marker and marker[0]==fence[0] and marker[1]>=fence[1] and not marker[2]: fence=None
            output.append(line); continue
        if marker: fence=(marker[0],marker[1]); output.append(line); continue
        new_line=line
        for mapping in mappings:
            count=new_line.count(mapping["from"])
            if count:
                new_line=new_line.replace(mapping["from"],mapping["to"])
                changed.append({"line":line_number,"classification":mapping["classification"],"from":mapping["from"],"to":mapping["to"],"occurrences":count})
        output.append(new_line)
    return "".join(output),changed

def _outside_fenced_code(text):
    """Remove fenced-code content from link and anchor analysis without changing line positions."""
    output=[]; fence=None
    for line in text.splitlines(keepends=True):
        marker=_fence_marker(line)
        if fence is not None:
            if marker and marker[0]==fence[0] and marker[1]>=fence[1] and not marker[2]: fence=None
            output.append((line[-2:] if line.endswith(chr(10)) and line.endswith(chr(13)+chr(10)) else (chr(10) if line.endswith(chr(10)) else ""))); continue
        if marker:
            fence=(marker[0],marker[1])
            output.append((line[-2:] if line.endswith(chr(10)) and line.endswith(chr(13)+chr(10)) else (chr(10) if line.endswith(chr(10)) else ""))); continue
        output.append(line)
    return "".join(output)

def _local_links(text):
    """Yield (decoded path, decoded fragment) for local Markdown/HTML destinations."""
    text=_outside_fenced_code(text)
    patterns=(
        r'!?\[[^\]]*\]\(\s*<?([^\s)>]+)>?',
        r'''(?i)\b(?:href|src)\s*=\s*["']([^"']+)["']''',
        r'''(?m)^\s*\[[^\]\n]+\]:\s*<?([^\s>]+)>?'''
    )
    for pattern in patterns:
        for match in re.finditer(pattern,text):
            destination=match.group(1).strip()
            parsed=urlsplit(destination)
            if parsed.scheme or parsed.netloc or destination.startswith("//"): continue
            yield unquote(parsed.path),unquote(parsed.fragment)

def _anchors(text):
    """Collect common Markdown heading slugs and explicit HTML/Markdown IDs."""
    text=_outside_fenced_code(text)
    anchors=set()
    for match in re.finditer(r"(?m)^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$",text):
        heading=match.group(1).strip()
        explicit=re.search(r"\s*\{#([^}]+)\}\s*$",heading)
        if explicit:
            anchors.add(explicit.group(1)); heading=heading[:explicit.start()].rstrip()
        slug=re.sub(r"[^\w -]","",heading.lower(),flags=re.UNICODE)
        anchors.add(re.sub(r"\s+","-",slug.strip()))
    anchors.update(re.findall(r'''(?i)\b(?:id|name)\s*=\s*["']([^"']+)["']''',text))
    return anchors

def build_plan(root,manifest):
    root=root.resolve(strict=True); files=[]; blockers=[]; scanned_text={}
    for relative in sorted(set(manifest["files"])):
        candidate=root/relative
        try:
            resolved=candidate.resolve(strict=True); resolved.relative_to(root)
        except (OSError,ValueError): blockers.append(f"{relative}: missing file or path escapes declared root"); continue
        if candidate.is_symlink() or not resolved.is_file(): blockers.append(f"{relative}: symlinks and non-regular files are excluded"); continue
        if resolved.stat().st_size>MAX_BYTES: blockers.append(f"{relative}: exceeds {MAX_BYTES}-byte limit"); continue
        try: before=resolved.read_text(encoding="utf-8")
        except (OSError,UnicodeDecodeError): blockers.append(f"{relative}: unreadable or non-UTF-8 file"); continue
        after,changes=transform_text(before,manifest["mappings"])
        scanned_text[relative]=before
        files.append({"path":relative,"changed":bool(changes),"change_count":len(changes),"changes":changes,"before_bytes":len(before.encode("utf-8")),"after_bytes":len(after.encode("utf-8"))})
    links=[]
    for source,content in sorted(scanned_text.items()):
        for target,fragment in _local_links(content):
            target_path=target or source
            candidate=(root/Path(source).parent/target_path) if not target_path.startswith("/") else (root/target_path.lstrip("/"))
            try:
                resolved=candidate.resolve(strict=True); resolved.relative_to(root)
                exists=resolved.is_file() or (resolved.is_dir() and any((resolved/name).is_file() for name in ("README.md","README.rst","index.md","index.html")))
            except (OSError,ValueError): exists=False; resolved=None
            anchor_exists=True
            if exists and fragment:
                if resolved.is_dir():
                    index=next((resolved/name for name in ("README.md","README.rst","index.md","index.html") if (resolved/name).is_file()),None)
                    anchor_path=str((Path(source).parent/target_path/index.name).as_posix()) if index else ""
                else: anchor_path=str(Path(source).parent.joinpath(target_path).as_posix()) if target_path else source
                anchor_content=scanned_text.get(anchor_path)
                if anchor_content is None and resolved.is_file():
                    try: anchor_content=resolved.read_text(encoding="utf-8") if resolved.stat().st_size<=MAX_BYTES else ""
                    except (OSError,UnicodeDecodeError): anchor_content=""
                anchor_exists=fragment in (_anchors(anchor_content or ""))
            record={"source":source,"target":target,"fragment":fragment,"exists":exists,"anchor_exists":anchor_exists}
            links.append(record)
            if not exists: blockers.append(f"{source}: unresolved local link target: {target or source}")
            elif fragment and not anchor_exists: blockers.append(f"{source}: unresolved local link anchor: {target or source}#{fragment}")
    return {"schema_version":"1.0","migration_id":manifest["migration_id"],"source_revision":manifest["source_revision"].lower(),"dry_run":True,"execution_enabled":False,"files_scanned":len(files),"files_changed":sum(1 for item in files if item["changed"]),"blockers":blockers,"files":files,"local_links_checked":len(links),"local_links":links,"anchors_checked":sum(1 for item in links if item["fragment"]),"preservation":{"fenced_code_blocks":True,"unlisted_files":True,"binary_and_oversized_files":True,"writes_performed":0}}

def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("manifest"); parser.add_argument("--root",required=True); parser.add_argument("--output"); args=parser.parse_args()
    try:
        manifest=json.loads(Path(args.manifest).read_text(encoding="utf-8")); root=Path(args.root)
        if not root.is_dir(): raise OSError("root must be an existing directory")
    except (OSError,json.JSONDecodeError) as exc: print(f"docs-migration-plan: cannot read inputs: {exc}",file=sys.stderr); return 2
    errors=validate_manifest(manifest)
    if errors:
        print(f"docs-migration-plan: rejected ({len(errors)} validation error(s))",file=sys.stderr)
        for error in errors: print(f"  - {error}",file=sys.stderr)
        return 1
    rendered=json.dumps(build_plan(root,manifest),indent=2,sort_keys=True)+"\n"
    if args.output: Path(args.output).write_text(rendered,encoding="utf-8")
    else: sys.stdout.write(rendered)
    return 0

if __name__=="__main__": raise SystemExit(main())
