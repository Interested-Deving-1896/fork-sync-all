#!/usr/bin/env python3
"""Static, read-only inventory of Git-platform automation surfaces.

Scans text files only. It never imports or executes repository code, contacts
providers, reads credential values, or performs mutations.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, sys
from pathlib import Path

SUFFIXES={".yml",".yaml",".sh",".bash",".py",".js",".ts",".json",".toml",".go",".rs",".rb",".php",".pl",".ps1"}
EXCLUDED={".git",".venv","venv","node_modules","vendor","dist","build","__pycache__"}
DISPATCH={
 "github_actions":re.compile(r"/actions/workflows/[^\s\"']+/dispatches|gh\s+workflow\s+run\b",re.I),
 "gitlab_pipeline":re.compile(r"/projects/[^\s\"']+/pipeline|trigger/pipeline|glab\s+pipeline\s+run",re.I),
 "repository_dispatch":re.compile(r"/dispatches\b",re.I),
}
MUTATIONS={
 "git_ref_write":re.compile(r"git\s+push\b|--force-with-lease|--mirror\b",re.I),
 "repository_content_write":re.compile(r"contents/[^\s\"']+|create[-_ ]repository|git/refs",re.I),
 "pull_request_write":re.compile(r"gh\s+pr\s+(create|merge|close|edit)\b|pulls?/[^\s\"']+/(merge|reviews)",re.I),
 "run_pipeline_control":re.compile(r"/actions/runs/.+/(cancel|rerun)|\b(cancel|retry).{0,40}(run|pipeline)",re.I),
 "settings_schedule_write":re.compile(r"branch_protection|rulesets|/schedules|gh\s+variable\s+set|secrets?\s+set",re.I),
}
CREDENTIAL=re.compile(r"secrets\.[A-Z0-9_]+|\b[A-Z][A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD)[A-Z0-9_]*\b",re.I)
CALLS=[
 re.compile(r"(?:bash|sh)\s+((?:scripts|fsa-api)/[\w./-]+\.sh)"),
 re.compile(r"python(?:3)?\s+((?:scripts|fsa-api)/[\w./-]+\.py)"),
 re.compile(r"uses:\s*\./([^\s]+\.ya?ml)"),
 re.compile(r"source\s+((?:scripts|fsa-api)/[\w./-]+\.sh)"),
]

def workflow_events(text):
 events=set(); active=False; event_indent=None
 for line in text.splitlines():
  if re.match(r"^on\s*:\s*(?:#.*)?$",line): active=True; event_indent=None; continue
  if active and line.strip() and not line.lstrip().startswith("#"):
   indent=len(line)-len(line.lstrip())
   if indent==0: active=False; continue
   if event_indent is None: event_indent=indent
   if indent==event_indent:
    m=re.match(r"^\s+([A-Za-z_][\w-]*)\s*:",line)
    if m: events.add(m.group(1))
 if re.search(r"(?m)^['\"]on['\"]\s*:",text): events.add("quoted_on_unparsed")
 return sorted(events)
def analyze(sources, revision=None, revision_verified=False, working_tree_clean=None, file_selection="provided_source_mapping", skipped_files=None):
 records=[]; edges=set(); dynamic=[]; skipped_files=skipped_files or []
 for path,text in sorted(sources.items()):
  wf=path.startswith(".github/workflows/") and path.endswith((".yml",".yaml"))
  rec={"path":path,"sha256":hashlib.sha256(text.encode()).hexdigest(),
       "kind":"workflow" if wf else "source_or_config","events":workflow_events(text) if wf else []}
  for number,line in enumerate(text.splitlines(),1):
   for kind,pattern in DISPATCH.items():
    if pattern.search(line): rec.setdefault("dispatch_sites",[]).append({"line":number,"category":kind,"evidence_sha256":hashlib.sha256(line.encode()).hexdigest()})
   for kind,pattern in MUTATIONS.items():
    if pattern.search(line): rec.setdefault("mutation_sites",[]).append({"line":number,"category":kind,"evidence_sha256":hashlib.sha256(line.encode()).hexdigest()})
   refs=sorted(set(CREDENTIAL.findall(line)))
   if refs: rec.setdefault("credential_references",[]).append({"line":number,"reference_names_only":refs})
   for pattern in CALLS:
    for match in pattern.finditer(line):
     target=match.group(1)
     if any(ch in target for ch in "$*{}"): dynamic.append({"caller":path,"line":number,"target_expression":target})
     else: edges.add((path,target))
   if re.search(r"\$\{\{[^}]*inputs\.[^}]+\}\}|\$\{[A-Z_][A-Z0-9_]*\}|\$[A-Z_][A-Z0-9_]*",line) and re.search(r"workflow|pipeline|dispatch|script",line,re.I):
    dynamic.append({"caller":path,"line":number,"target_expression":"dynamic_interpolation"})
  records.append(rec)
 known=set(sources)
 unresolved=[{"caller":a,"target":b} for a,b in sorted(edges) if b not in known]
 findings=[]
 for rec in records:
  for site in rec.get("dispatch_sites",[])+rec.get("mutation_sites",[]):
   dispatch=site["category"] in DISPATCH
   findings.append({"code":"dispatch_site_requires_policy_trace" if dispatch else "mutation_site_requires_writer_trace",
    "severity":"review","source":{"path":rec["path"],"line":site["line"]},"operation":site["category"],
    "message":"Trace exact caller, provider target, credential class, and mandatory authorization boundary; do not execute automatically."})
 plan=[{"finding_code":f["code"],"source":f["source"],"target":None,"mutation_class":f["operation"],
        "status":"blocked_target_and_authorization_unverified",
        "proposed_action":"Resolve exact target and writer boundary; no automatic patch or execution."} for f in findings]
 limitations=[
  "Static text analysis cannot resolve runtime-generated paths, indirect calls, external reusable workflows, or provider-side configuration.",
  "No provider API, credential scope/value, ruleset, environment approval, or live schedule was queried.",
  "Detected lines are candidates, not proof of reachability; this scan does not prove complete call-graph coverage."
 ]
 return {"schema_version":1,"engine":{"id":"agnostic-git-platform-audit-resolve","version":"0.1.0","mode":"static_read_only"},
  "source":{"revision":revision or "unknown","revision_verified":bool(revision_verified),"working_tree_clean":working_tree_clean,"file_selection":file_selection},
  "safety":{"read_only":True,"executed_repository_code":False,"provider_requests":0,"credential_values_read":False,"mutations_performed":0},
  "status":"incomplete_static_inventory",
  "coverage":{"files_scanned":len(records),"workflow_files":sum(r["kind"]=="workflow" for r in records),
   "dispatch_sites":sum(len(r.get("dispatch_sites",[])) for r in records),
   "potential_mutation_sites":sum(len(r.get("mutation_sites",[])) for r in records),
   "credential_reference_sites":sum(len(r.get("credential_references",[])) for r in records),
   "static_call_edges":len(edges),"unresolved_static_edges":len(unresolved),
   "dynamic_or_unresolved_edges":len(dynamic)+len(unresolved),"files_skipped":len(skipped_files),"complete":False,"limitations":limitations},
  "files":records,"skipped_files":skipped_files,"call_edges":[{"caller":a,"target":b,"kind":"static_reference"} for a,b in sorted(edges)],
  "unresolved_edges":unresolved,"dynamic_edges":sorted(dynamic,key=lambda x:(x["caller"],x["line"])),
  "findings":sorted(findings,key=lambda x:(x["source"]["path"],x["source"]["line"],x["code"])),
  "remediation_plan":plan,"remediation_execution":"none"}

def scan(root, revision=None):
 root=Path(root).resolve()
 if revision and not re.fullmatch(r"[0-9a-f]{40,64}",revision): raise ValueError("revision must be a full hexadecimal Git object ID")
 try:
  head=subprocess.run(["git","-C",str(root),"rev-parse","HEAD"],check=True,capture_output=True,text=True,timeout=5).stdout.strip()
  if not re.fullmatch(r"[0-9a-f]{40,64}",head): raise ValueError("Git returned an invalid HEAD revision")
  if revision and revision!=head: raise ValueError("--revision must match the checked-out Git HEAD")
  status=subprocess.run(["git","-C",str(root),"status","--porcelain","--untracked-files=all"],check=True,capture_output=True,text=True,timeout=10).stdout
  clean=not bool(status.strip())
  tracked=subprocess.run(["git","-C",str(root),"ls-files","-z"],check=True,capture_output=True,timeout=10).stdout
  names=[Path(value.decode("utf-8","surrogateescape")) for value in tracked.split(b"\0") if value]
  selected=head; verified=clean; selection="tracked_git_files"
 except (OSError,subprocess.SubprocessError):
  clean=None; verified=False; selected=revision if revision and re.fullmatch(r"[0-9a-f]{40,64}",revision) else None
  names=[p.relative_to(root) for p in sorted(root.rglob("*")) if p.is_file()]
  selection="filesystem_export_unverified"
 sources={}; skipped=[]
 for relative in names:
  path=root/relative
  if path.suffix.lower() not in SUFFIXES or any(p in EXCLUDED for p in relative.parts): continue
  if path.is_symlink(): skipped.append({"path":relative.as_posix(),"reason":"symlink_not_followed"}); continue
  if not path.is_file(): skipped.append({"path":relative.as_posix(),"reason":"missing_from_worktree"}); continue
  try:
   size=path.stat().st_size
   if size>2_000_000: skipped.append({"path":relative.as_posix(),"reason":"file_size_limit"}); continue
   sources[relative.as_posix()]=path.read_text(encoding="utf-8")
  except UnicodeDecodeError: skipped.append({"path":relative.as_posix(),"reason":"non_utf8_text"}); continue
  except OSError: skipped.append({"path":relative.as_posix(),"reason":"read_error"}); continue
 return analyze(sources,selected,verified,clean,selection,skipped)
def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("--root",type=Path,default=Path.cwd())
 parser.add_argument("--revision")
 parser.add_argument("--output",type=Path)
 args=parser.parse_args(); root=args.root.resolve()
 if args.output:
  output=args.output.resolve()
  try: output.relative_to(root)
  except ValueError: pass
  else: parser.error("--output must be outside the scanned repository root")
 try: report=scan(root,args.revision)
 except ValueError as exc: parser.error(str(exc))
 rendered=json.dumps(report,indent=2,sort_keys=True)+"\n"
 if args.output: output.parent.mkdir(parents=True,exist_ok=True); output.write_text(rendered,encoding="utf-8")
 else: sys.stdout.write(rendered)
 return 0

if __name__=="__main__": raise SystemExit(main())
