#!/usr/bin/env python3
"""
validate-workflow-guards.py

Checks run on every push/PR that touches workflows, .gitlab-ci.yml, or
config/workflow-sync.yml:

Check 1 — rate_limit_rerun guard completeness
  Every GitHub Actions workflow that declares a `rate_limit_rerun` input
  must also have `inputs.rate_limit_rerun != 'true'` in a job-level `if:`
  condition. Without this guard a re-dispatched workflow that fails again
  will be picked up by the next scan cycle, creating an infinite loop.

Check 2 — .gitlab-ci.yml script existence
  Every `bash scripts/<name>.sh` reference in .gitlab-ci.yml must resolve
  to an actual file in scripts/. Catches renames/deletions before they
  cause silent GitLab CI failures.

Check 3 — workflow-sync.yml manifest consistency
  For every entry in config/workflow-sync.yml `paired` list:
    a. github.workflow_file exists in .github/workflows/
    b. gitlab.job exists in .gitlab-ci.yml
    c. every script listed under scripts exists in scripts/
  For every entry in github_only:
    d. workflow_file exists in .github/workflows/
  For every entry in gitlab_only:
    e. job exists in .gitlab-ci.yml

Check 4 — workflow-quota-costs.yml name consistency
  Every `name:` entry in config/workflow-quota-costs.yml must match the
  `name:` field of an actual workflow file in .github/workflows/. Catches
  stale entries left behind after a workflow is renamed or removed. The
  registered min_quota must also be at least every literal workflow
  MIN_QUOTA, QUOTA_FLOOR, or START_QUOTA value, plus any directly invoked
  script default that the workflow does not override.

Check 6 — workflow_run trigger + reusable workflow call
  GitHub prohibits calling a reusable workflow (uses: ./.github/workflows/...)
  from a workflow_run-triggered workflow. The combination produces
  startup_failure at dispatch time even though the YAML is syntactically valid.
  Flags any workflow that has both a workflow_run trigger and a job-level
  local reusable workflow call.

Check 7 — checkout before quota-snapshot.sh
  quota-snapshot.sh sources time_format.py via a path relative to
  BASH_SOURCE[0]. Without actions/checkout the file does not exist on the
  runner. Flags any job that sources quota-snapshot.sh without a preceding
  actions/checkout step in the same job.

Check 9 — workflow topology and scheduling
  Workflow names must be unique, workflow_run may name only one upstream,
  scheduled/workflow_run workflows need concurrency, trigger chains may not
  reach three levels, and exact cron expressions may not collide.

Check 10 — immutable third-party actions
  Every external uses: reference must be pinned to a full commit SHA.

Check 11 — shell helper output safety
  Logging helpers write to stderr and gh_get is defined only by the canonical
  scripts/includes/gh-api.sh implementation.

Exit codes:
  0 — all checks passed
  1 — one or more checks failed (errors printed to stdout)
"""

import sys
import re
import os
import glob

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS_DIR = os.path.join(REPO_ROOT, ".github", "workflows")
GITLAB_CI = os.path.join(REPO_ROOT, ".gitlab-ci.yml")
SCRIPTS_DIR = os.path.join(REPO_ROOT, "scripts")
SYNC_MANIFEST = os.path.join(REPO_ROOT, "config", "workflow-sync.yml")
QUOTA_COSTS = os.path.join(REPO_ROOT, "config", "workflow-quota-costs.yml")
QUOTA_DOCS = os.path.join(REPO_ROOT, "DOCS", "quota-costs.md")

errors = []
warnings = []


# ── Check 1: rate_limit_rerun guard completeness ──────────────────────────────

for wf_path in sorted(glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                      glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))):
    wf_name = os.path.basename(wf_path)
    with open(wf_path) as f:
        content = f.read()

    # Only flag workflows that declare rate_limit_rerun as a workflow_dispatch
    # input (indented under `inputs:` inside a `workflow_dispatch:` block).
    # A bare string match would catch step names, comments, etc.
    if not re.search(r"^\s{6,}rate_limit_rerun\s*:", content, re.MULTILINE):
        continue

    # Workflow declares the input — verify the job-level guard is present.
    # Accept either form:
    #   if: inputs.rate_limit_rerun != 'true'
    #   if: ... && inputs.rate_limit_rerun != 'true'
    #   if: inputs.rate_limit_rerun != "true"
    guard_pattern = re.compile(
        r"""inputs\.rate_limit_rerun\s*!=\s*['"]true['"]"""
    )
    if not guard_pattern.search(content):
        errors.append(
            f"[guard] {wf_name}: declares rate_limit_rerun input but has no "
            f"job-level guard.\n"
            f"  Add to the primary job: if: inputs.rate_limit_rerun != 'true'"
        )


# ── Check 2: .gitlab-ci.yml script existence ─────────────────────────────────

gl_content = ""
if os.path.exists(GITLAB_CI):
    with open(GITLAB_CI) as f:
        gl_content = f.read()

    referenced = set(re.findall(r"bash scripts/([a-zA-Z0-9_-]+\.sh)", gl_content))
    for script_name in sorted(referenced):
        script_path = os.path.join(SCRIPTS_DIR, script_name)
        if not os.path.isfile(script_path):
            errors.append(
                f"[gitlab-ci] scripts/{script_name} is referenced in "
                f".gitlab-ci.yml but does not exist."
            )
else:
    warnings.append(f".gitlab-ci.yml not found — skipping GitLab CI script check")


# ── Check 3: workflow-sync.yml manifest consistency ──────────────────────────
#
# Minimal YAML parser — avoids a PyYAML dependency. Reads only the fields
# the validator needs: paired[].github.workflow_file, paired[].gitlab.job,
# paired[].scripts[], github_only[].workflow_file, gitlab_only[].job.

def parse_sync_manifest(path):
    """
    Returns:
      paired      — list of dicts with keys: name, scripts, github, gitlab
                    gitlab may include an optional script override
      github_only — list of workflow_file strings
      gitlab_only — list of job strings
    """
    with open(path) as f:
        lines = f.readlines()

    paired = []
    github_only = []
    gitlab_only = []

    section = None       # 'paired' | 'github_only' | 'gitlab_only'
    current = {}         # current paired entry being built
    sub = None           # 'github' | 'gitlab' | 'scripts' | None
    in_scripts = False

    def flush():
        nonlocal current
        if current:
            paired.append(current)
        current = {}

    for raw in lines:
        line = raw.rstrip()
        stripped = line.lstrip()
        indent = len(line) - len(stripped)

        if not stripped or stripped.startswith("#"):
            continue

        # Top-level section headers
        if re.match(r"^paired\s*:", line):
            flush()
            section = "paired"
            sub = None
            continue
        if re.match(r"^github_only\s*:", line):
            flush()
            section = "github_only"
            continue
        if re.match(r"^gitlab_only\s*:", line):
            flush()
            section = "gitlab_only"
            continue

        if section == "paired":
            # New entry
            if re.match(r"^  - ", line):
                flush()
                current = {"scripts": [], "github": {}, "gitlab": {}}
                sub = None
                in_scripts = False
                m = re.match(r"^  - name:\s*(.+)", line)
                if m:
                    current["name"] = m.group(1).strip()
                continue

            if indent == 4:
                in_scripts = False
                if re.match(r"    scripts\s*:", line):
                    in_scripts = True
                    sub = "scripts"
                    continue
                if re.match(r"    github\s*:", line):
                    sub = "github"
                    continue
                if re.match(r"    gitlab\s*:", line):
                    sub = "gitlab"
                    continue
                if re.match(r"    env_vars\s*:", line):
                    sub = "env_vars"
                    continue
                sub = None

            if indent == 6:
                if sub == "scripts":
                    m = re.match(r"      - ([a-zA-Z0-9_-]+\.sh)", line)
                    if m:
                        current["scripts"].append(m.group(1))
                elif sub == "github":
                    m = re.match(r"      workflow_file:\s*(.+)", line)
                    if m:
                        current["github"]["workflow_file"] = m.group(1).strip()
                    m = re.match(r"      schedule:\s*(.+)", line)
                    if m:
                        current["github"]["schedule"] = m.group(1).strip().strip("\"'")
                elif sub == "gitlab":
                    m = re.match(r"      job:\s*(.+)", line)
                    if m:
                        current["gitlab"]["job"] = m.group(1).strip()
                    m = re.match(r"      cadence:\s*(.+)", line)
                    if m:
                        current["gitlab"]["cadence"] = m.group(1).strip()
                    m = re.match(r"      script:\s*([a-zA-Z0-9_./-]+)", line)
                    if m:
                        current["gitlab"]["script"] = m.group(1).strip()

        elif section == "github_only":
            m = re.match(r"  - workflow_file:\s*(.+)", line)
            if m:
                github_only.append(m.group(1).strip())

        elif section == "gitlab_only":
            m = re.match(r"  - job:\s*(.+)", line)
            if m:
                gitlab_only.append(m.group(1).strip())

    flush()
    return paired, github_only, gitlab_only


if os.path.exists(SYNC_MANIFEST):
    paired, github_only, gitlab_only = parse_sync_manifest(SYNC_MANIFEST)

    # Extract GitLab job names from .gitlab-ci.yml for existence checks
    gl_jobs = set()
    if gl_content:
        reserved = {
            "stages", "default", "variables", "include", "workflow",
            "image", "services", "before_script", "after_script",
        }
        for m in re.finditer(r"^([a-zA-Z][a-zA-Z0-9_:.-]+):\s*$", gl_content, re.MULTILINE):
            name = m.group(1)
            if name not in reserved:
                gl_jobs.add(name)

    # 3a/3b/3c — paired entries
    for entry in paired:
        entry_name = entry.get("name", "?")

        wf_file = entry.get("github", {}).get("workflow_file", "")
        if wf_file:
            wf_path = os.path.join(WORKFLOWS_DIR, wf_file)
            if not os.path.isfile(wf_path):
                errors.append(
                    f"[sync-manifest] paired '{entry_name}': "
                    f"github.workflow_file '{wf_file}' not found in .github/workflows/"
                )

        gl_job = entry.get("gitlab", {}).get("job", "")
        if gl_job and gl_content:
            if gl_job not in gl_jobs:
                errors.append(
                    f"[sync-manifest] paired '{entry_name}': "
                    f"gitlab.job '{gl_job}' not found in .gitlab-ci.yml"
                )

        for script in entry.get("scripts", []):
            script_path = os.path.join(SCRIPTS_DIR, script)
            if not os.path.isfile(script_path):
                errors.append(
                    f"[sync-manifest] paired '{entry_name}': "
                    f"script '{script}' not found in scripts/"
                )

        gitlab_script = entry.get("gitlab", {}).get("script", "")
        if gitlab_script:
            # The override is a path relative to scripts/, just like entries in scripts[].
            script_path = os.path.normpath(os.path.join(SCRIPTS_DIR, gitlab_script))
            if not script_path.startswith(SCRIPTS_DIR + os.sep) or not os.path.isfile(script_path):
                errors.append(
                    f"[sync-manifest] paired '{entry_name}': "
                    f"gitlab.script '{gitlab_script}' not found in scripts/"
                )

    # 3d — github_only entries
    for wf_file in github_only:
        wf_path = os.path.join(WORKFLOWS_DIR, wf_file)
        if not os.path.isfile(wf_path):
            errors.append(
                f"[sync-manifest] github_only: '{wf_file}' not found in "
                f".github/workflows/ — remove from manifest or create the workflow"
            )

    # 3e — gitlab_only entries
    if gl_content:
        for gl_job in gitlab_only:
            if gl_job not in gl_jobs:
                errors.append(
                    f"[sync-manifest] gitlab_only: job '{gl_job}' not found in "
                    f".gitlab-ci.yml — remove from manifest or add the job"
                )

    # Coverage warning: GitHub workflows not mentioned in manifest at all
    all_manifest_wf = set()
    for entry in paired:
        wf = entry.get("github", {}).get("workflow_file", "")
        if wf:
            all_manifest_wf.add(wf)
    all_manifest_wf.update(github_only)

    for wf_path in sorted(glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                          glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))):
        wf_name = os.path.basename(wf_path)
        if wf_name not in all_manifest_wf:
            warnings.append(
                f"[sync-manifest] {wf_name} is not listed in workflow-sync.yml "
                f"(add to paired or github_only)"
            )

else:
    warnings.append(
        f"config/workflow-sync.yml not found — skipping manifest consistency checks"
    )


# ── Check 4: workflow-quota-costs.yml name consistency ───────────────────────
#
# Build the set of `name:` values declared by actual workflow files, then
# flag any entry in workflow-quota-costs.yml whose name has no match.
# Uses line-by-line scans for names and safe YAML parsing for quota floors.

if os.path.exists(QUOTA_COSTS):
    # Collect workflow names from .github/workflows/*.yml
    actual_wf_names = set()
    for wf_path in sorted(glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                          glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))):
        with open(wf_path) as f:
            for line in f:
                m = re.match(r"^name:\s*(.+)", line)
                if m:
                    raw = m.group(1).strip()
                    # Strip surrounding quotes (YAML allows name: "Foo" or name: 'Foo')
                    if len(raw) >= 2 and raw[0] in ('"', "'") and raw[-1] == raw[0]:
                        raw = raw[1:-1]
                    actual_wf_names.add(raw)
                    break  # only the top-level `name:` matters

    # Collect names from workflow-quota-costs.yml
    costs_names = []
    with open(QUOTA_COSTS) as f:
        for line in f:
            m = re.match(r"^- name:\s*(.+)", line)
            if m:
                costs_names.append(m.group(1).strip())

    for entry_name in costs_names:
        if entry_name not in actual_wf_names:
            errors.append(
                f"[quota-costs] '{entry_name}' in workflow-quota-costs.yml has no "
                f"matching workflow name in .github/workflows/ — "
                f"remove the entry or rename it to match the workflow's `name:` field"
            )

    # Fail closed when the central registry would admit a workflow below a
    # literal floor enforced by that workflow. Parse YAML structurally so
    # nested job/step env blocks and quoted numeric values are handled safely.
    try:
        import yaml as _quota_yaml

        with open(QUOTA_COSTS) as _quota_handle:
            _quota_config = _quota_yaml.safe_load(_quota_handle) or {}
        _registered_floors = {
            entry.get("name"): entry.get("min_quota")
            for entry in (_quota_config.get("workflows") or [])
            if isinstance(entry, dict) and entry.get("name")
        }

        if os.path.exists(QUOTA_DOCS):
            with open(QUOTA_DOCS) as _quota_docs_handle:
                for _docs_line in _quota_docs_handle:
                    _docs_match = re.match(r"^\| ([^|]+?) \| ([0-9]+) \|", _docs_line)
                    if not _docs_match:
                        continue
                    _docs_name = _docs_match.group(1).strip()
                    _docs_floor = int(_docs_match.group(2))
                    _registry_floor = _registered_floors.get(_docs_name)
                    if isinstance(_registry_floor, int) and _docs_floor != _registry_floor:
                        errors.append(
                            f"[quota-docs] {_docs_name}: documented min_quota "
                            f"{_docs_floor} does not match registry {_registry_floor}"
                        )

        def _literal_quota_floors(value):
            found = []
            if isinstance(value, dict):
                for key, nested in value.items():
                    if key in {"MIN_QUOTA", "QUOTA_FLOOR", "START_QUOTA"}:
                        if isinstance(nested, int) and not isinstance(nested, bool):
                            found.append(nested)
                        elif isinstance(nested, str) and nested.isdigit():
                            found.append(int(nested))
                    found.extend(_literal_quota_floors(nested))
            elif isinstance(value, list):
                for nested in value:
                    found.extend(_literal_quota_floors(nested))
            return found

        _script_floor_pattern = re.compile(
            r'\b(MIN_QUOTA|QUOTA_FLOOR|START_QUOTA)=["\']?'
            r'\$\{(MIN_QUOTA|QUOTA_FLOOR|START_QUOTA):-([0-9]+)\}'
        )

        def _env_keys(value):
            return set(value) if isinstance(value, dict) else set()

        def _invoked_script_floors(workflow):
            found = []
            workflow_env = _env_keys(workflow.get("env"))
            jobs = workflow.get("jobs") or {}
            if not isinstance(jobs, dict):
                return found
            for job in jobs.values():
                if not isinstance(job, dict):
                    continue
                job_env = workflow_env | _env_keys(job.get("env"))
                for step in job.get("steps") or []:
                    if not isinstance(step, dict) or not isinstance(step.get("run"), str):
                        continue
                    step_env = job_env | _env_keys(step.get("env"))
                    script_refs = set(
                        re.findall(
                            r"(?:bash|source)\s+(scripts/[A-Za-z0-9_./-]+\.sh)",
                            step["run"],
                        )
                    )
                    for script_ref in script_refs:
                        script_path = os.path.normpath(os.path.join(REPO_ROOT, script_ref))
                        if not script_path.startswith(SCRIPTS_DIR + os.sep) or not os.path.isfile(script_path):
                            continue
                        with open(script_path) as script_handle:
                            defaults = _script_floor_pattern.findall(script_handle.read())
                        for floor_key, inner_key, floor_value in defaults:
                            if floor_key == inner_key and floor_key not in step_env:
                                found.append(int(floor_value))
            return found

        for _quota_wf_path in sorted(
            glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml"))
            + glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))
        ):
            with open(_quota_wf_path) as _quota_wf_handle:
                _quota_wf_text = _quota_wf_handle.read()
            _quota_workflow = _quota_yaml.safe_load(_quota_wf_text) or {}
            if not isinstance(_quota_workflow, dict):
                continue
            _quota_name = _quota_workflow.get("name")
            _declared_floors = _literal_quota_floors(_quota_workflow)
            # A shell default is effective when the exact step invoking that
            # script has no workflow-, job-, or step-level override. A quota
            # value on an unrelated pre-flight step must not mask the default.
            _declared_floors.extend(_invoked_script_floors(_quota_workflow))
            if not _quota_name or not _declared_floors:
                continue
            _declared_floor = max(_declared_floors)
            _registered_floor = _registered_floors.get(_quota_name)
            if isinstance(_registered_floor, int) and _registered_floor < _declared_floor:
                errors.append(
                    f"[quota-floor] {os.path.basename(_quota_wf_path)}: registry "
                    f"min_quota {_registered_floor} is below the workflow's effective "
                    f"floor {_declared_floor} — raise config/workflow-quota-costs.yml"
                )
    except Exception as _quota_error:
        errors.append(f"[quota-floor] unable to validate quota floors: {_quota_error}")
else:
    warnings.append(
        "config/workflow-quota-costs.yml not found — skipping quota-costs name check"
    )


# ── Check 5: workflow_run trigger name validity ───────────────────────────────
#
# Build the set of actual workflow names, then flag any workflow_run.workflows
# entry that references a name not present in that set.
# Uses PyYAML (already imported via the sync-manifest section above) to parse
# each workflow file rather than regex, so nested structures are handled correctly.

try:
    import yaml as _yaml

    # Collect all actual workflow names
    wf_names_for_check5 = set()
    for _wf_path in sorted(glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                           glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))):
        try:
            _data = _yaml.safe_load(open(_wf_path))
            if isinstance(_data, dict) and "name" in _data:
                wf_names_for_check5.add(_data["name"])
        except Exception:
            pass

    # Check each workflow's workflow_run triggers
    for _wf_path in sorted(glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                           glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))):
        _wf_name = os.path.basename(_wf_path)
        try:
            _data = _yaml.safe_load(open(_wf_path))
            if not isinstance(_data, dict):
                continue
            # PyYAML parses the bare key `on` as Python True
            _on = _data.get("on") or _data.get(True) or {}
            if not isinstance(_on, dict):
                continue
            _wr = _on.get("workflow_run")
            if not isinstance(_wr, dict):
                continue
            for _ref in _wr.get("workflows", []):
                if _ref not in wf_names_for_check5:
                    errors.append(
                        f"[workflow-run] {_wf_name}: references workflow_run trigger "
                        f"'{_ref}' which does not match any workflow name in "
                        f".github/workflows/ — rename or remove it"
                    )
        except Exception:
            pass

except ImportError:
    warnings.append("PyYAML not available — skipping workflow_run name check")


# ── Check 6: workflow_run trigger + reusable workflow call ────────────────────
#
# GitHub prohibits calling a reusable workflow (uses: ./.github/workflows/...)
# from a workflow_run-triggered workflow. The combination causes startup_failure
# at dispatch time. Detect it by checking for both patterns in the same file.

for _wf_path in sorted(glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                       glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))):
    _wf_name = os.path.basename(_wf_path)
    _content = open(_wf_path).read()
    # Has workflow_run trigger?
    _has_wf_run = bool(re.search(r'^\s+workflow_run:', _content, re.MULTILINE))
    if not _has_wf_run:
        continue
    # Has a job-level local reusable workflow call? (4-space indent + uses: ./)
    _has_reusable = bool(re.search(r'^\s{4}uses:\s+\./', _content, re.MULTILINE))
    if _has_reusable:
        _calls = re.findall(r'^\s{4}uses:\s+(\S+)', _content, re.MULTILINE)
        errors.append(
            f"[wf-run+reusable] {_wf_name}: combines workflow_run trigger with "
            f"local reusable workflow call(s) {_calls} — GitHub rejects this "
            f"combination with startup_failure. Inline the called workflow's "
            f"logic instead."
        )


# ── Check 7: checkout before quota-snapshot.sh ───────────────────────────────
#
# quota-snapshot.sh sources time_format.py via a path relative to BASH_SOURCE[0].
# Without actions/checkout the file does not exist on the runner, causing
# "No such file or directory" on the source call.
#
# For each job that sources quota-snapshot.sh, verify that actions/checkout
# appears earlier in the same job's step list.

for _wf_path in sorted(glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                       glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))):
    _wf_name = os.path.basename(_wf_path)
    _content = open(_wf_path).read()

    if "quota-snapshot.sh" not in _content:
        continue

    _lines = _content.splitlines()

    # Identify job sections by 2-space-indented keys under 'jobs:'
    _job_sections = []
    _current_job = None
    _current_start = None
    for _i, _line in enumerate(_lines):
        if re.match(r'^  [a-zA-Z0-9_-]+:\s*$', _line):
            if _current_job is not None:
                _job_sections.append((_current_job, _current_start, _i - 1))
            _current_job = _line.strip().rstrip(':')
            _current_start = _i
    if _current_job is not None:
        _job_sections.append((_current_job, _current_start, len(_lines) - 1))

    for _job_name, _job_start, _job_end in _job_sections:
        _job_lines = _lines[_job_start:_job_end + 1]

        _checkout_idx = None
        _quota_idx = None

        for _j, _line in enumerate(_job_lines):
            if re.search(r'uses:\s+actions/checkout', _line) and _checkout_idx is None:
                _checkout_idx = _j
            if "quota-snapshot.sh" in _line and _quota_idx is None:
                _quota_idx = _j

        if _quota_idx is None:
            continue  # job doesn't use quota-snapshot

        if _checkout_idx is None:
            errors.append(
                f"[checkout-order] {_wf_name} / {_job_name}: sources quota-snapshot.sh "
                f"but has no actions/checkout step — add checkout before the Quota "
                f"pre-flight step"
            )
        elif _quota_idx < _checkout_idx:
            errors.append(
                f"[checkout-order] {_wf_name} / {_job_name}: quota-snapshot.sh sourced "
                f"at step ~L{_quota_idx + _job_start + 1} before actions/checkout at "
                f"~L{_checkout_idx + _job_start + 1} — swap the step order"
            )


# ── Check 8: stray fi after quota_snapshot ───────────────────────────────────
#
# A bare `fi` without a matching `if` in a run: block causes bash to exit with
# "syntax error near unexpected token 'fi'" (exit code 2), failing the step.
# The most common cause is a stray `fi` left immediately after `quota_snapshot`
# during a refactor that removed the surrounding if/fi wrapper.
#
# Full if/fi balance counting is unreliable in YAML run: blocks because `if`
# also appears inside Python -c "..." strings, heredocs, and inline comments.
# Instead we detect the specific known-bad pattern: a bare `fi` on its own line
# within 3 lines of a `quota_snapshot` call, with no intervening `if` opener.

_QS_FI_IF   = re.compile(r'^\s+if\s+[\[\(!]')   # bash if opener (not Python)
_QS_FI_BARE = re.compile(r'^\s+fi\s*(#.*)?$')    # bare fi line

for _wf_path in sorted(glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                       glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))):
    _wf_name = os.path.basename(_wf_path)
    _content  = open(_wf_path).read()

    for _m in re.finditer(
        r'^\s+run:\s*[|>][ \t]*\n((?:(?!\n\s{0,6}\S).*\n)*)',
        _content, re.MULTILINE
    ):
        _block_lines = _m.group(1).splitlines()
        _start_line  = _content[: _m.start()].count('\n') + 1

        for _i, _bl in enumerate(_block_lines):
            if not re.match(r'\s+quota_snapshot\s*$', _bl):
                continue
            # Look ahead up to 3 lines for a bare fi with no intervening if
            _found_if = False
            for _j in range(_i + 1, min(_i + 4, len(_block_lines))):
                if _QS_FI_IF.match(_block_lines[_j]):
                    _found_if = True
                    break
                if _QS_FI_BARE.match(_block_lines[_j]):
                    if not _found_if:
                        _fi_lineno = _start_line + _j + 1
                        errors.append(
                            f"[fi-balance] {_wf_name} ~L{_fi_lineno}: stray `fi` "
                            f"after quota_snapshot with no matching `if` — causes "
                            f"'syntax error near unexpected token fi' (exit 2)"
                        )
                    break


# ── Check 9: workflow topology and scheduling ────────────────────────────────

try:
    import yaml as _topology_yaml
    from collections import defaultdict as _defaultdict

    _documents = []
    _names = _defaultdict(list)
    _schedules = _defaultdict(list)
    _upstreams = {}

    for _wf_path in sorted(glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                           glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))):
        try:
            _wf = _topology_yaml.safe_load(open(_wf_path)) or {}
        except Exception:
            continue  # YAML parse failures are reported by the full audit.
        if not isinstance(_wf, dict):
            continue
        _filename = os.path.basename(_wf_path)
        _name = _wf.get("name", "")
        if _name:
            _names[_name].append(_filename)
        # PyYAML 1.1 resolves the bare key `on` to boolean True.
        _triggers = _wf.get("on", _wf.get(True, {})) or {}
        if not isinstance(_triggers, dict):
            _triggers = {}
        _wr = _triggers.get("workflow_run") or {}
        _ups = _wr.get("workflows", []) if isinstance(_wr, dict) else []
        _upstreams[_name] = list(_ups or [])
        if len(_ups or []) > 1:
            errors.append(
                f"[topology] {_filename}: workflow_run names {len(_ups)} upstreams; "
                "route completions through workflow-completion-router.yml instead"
            )
        if ("schedule" in _triggers or "workflow_run" in _triggers) and "concurrency" not in _wf:
            errors.append(
                f"[concurrency] {_filename}: scheduled/workflow_run workflow has no "
                "top-level concurrency group"
            )
        for _schedule in _triggers.get("schedule", []) or []:
            if isinstance(_schedule, dict) and _schedule.get("cron"):
                _schedules[_schedule["cron"]].append(_filename)

    for _name, _files in sorted(_names.items()):
        if len(_files) > 1:
            errors.append(
                f"[workflow-name] duplicate workflow name {_name!r}: {', '.join(_files)}"
            )

    def _trigger_depth(_name, _visited=None):
        _visited = set() if _visited is None else set(_visited)
        if _name in _visited:
            return 0
        _visited.add(_name)
        _parents = _upstreams.get(_name, [])
        return 1 + max(
            [_trigger_depth(_parent, _visited) for _parent in _parents] or [0]
        )

    for _name in sorted(_upstreams):
        _depth = _trigger_depth(_name)
        if _depth >= 3:
            errors.append(
                f"[topology] workflow_run chain depth {_depth} reaches {_name!r}; "
                "route the completion through workflow-completion-router.yml"
            )

    for _cron, _files in sorted(_schedules.items()):
        if len(_files) > 1:
            errors.append(
                f"[schedule] exact cron collision {_cron!r}: {', '.join(_files)}"
            )
except ImportError:
    warnings.append("PyYAML not available — skipping workflow topology checks")


# ── Check 10: immutable third-party action pins ───────────────────────────────

_USES_LINE = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+)", re.MULTILINE)
_FULL_SHA = re.compile(r"^[0-9a-fA-F]{40}$")
for _wf_path in sorted(glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                       glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))):
    _wf_name = os.path.basename(_wf_path)
    for _uses in _USES_LINE.findall(open(_wf_path).read()):
        if _uses.startswith("./"):
            continue
        _ref = _uses.rsplit("@", 1)[-1] if "@" in _uses else ""
        if not _FULL_SHA.fullmatch(_ref):
            errors.append(
                f"[action-pin] {_wf_name}: {_uses!r} is not pinned to a full commit SHA"
            )


# ── Check 11: shell helper output and canonical gh_get ────────────────────────

_GH_API_INCLUDE = os.path.normpath(os.path.join(SCRIPTS_DIR, "includes", "gh-api.sh"))
_LOG_HELPER = re.compile(r"^\s*(?:info|warn|dry|log)\(\)\s*\{.*\becho\b")
_LOCAL_GH_GET = re.compile(r"^\s*gh_get\(\)\s*\{")
for _script_path in sorted(glob.glob(os.path.join(SCRIPTS_DIR, "**", "*.sh"), recursive=True)):
    with open(_script_path) as _script_file:
        for _line_number, _line in enumerate(_script_file, 1):
            if _LOG_HELPER.search(_line) and ">&2" not in _line:
                errors.append(
                    f"[logging] {os.path.relpath(_script_path, REPO_ROOT)}:{_line_number}: "
                    "logging helper must write to stderr"
                )
            if (_LOCAL_GH_GET.search(_line) and
                    os.path.normpath(_script_path) != _GH_API_INCLUDE):
                errors.append(
                    f"[gh-get] {os.path.relpath(_script_path, REPO_ROOT)}:{_line_number}: "
                    "source scripts/includes/gh-api.sh instead of defining gh_get"
                )


# ── Report ────────────────────────────────────────────────────────────────────

if warnings:
    for w in warnings:
        print(f"  ⚠ {w}")

if errors:
    print(f"\nvalidate-workflow-guards: {len(errors)} error(s) found\n")
    for err in errors:
        print(f"  ✗ {err}")
    sys.exit(1)
else:
    wf_count = len(glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                   glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml")))
    manifest_note = f", {len(paired)} paired jobs verified" if os.path.exists(SYNC_MANIFEST) else ""
    costs_note = f", {len(costs_names)} quota-cost entries verified" if os.path.exists(QUOTA_COSTS) else ""
    wr_count = sum(
        1 for _wf_path in glob.glob(os.path.join(WORKFLOWS_DIR, "*.yml")) +
                          glob.glob(os.path.join(WORKFLOWS_DIR, "*.yaml"))
        if "workflow_run" in open(_wf_path).read()
    )
    wr_note = f", {wr_count} workflow_run triggers verified"
    print(
        f"validate-workflow-guards: all checks passed "
        f"({wf_count} workflows, .gitlab-ci.yml script refs verified{manifest_note}{costs_note}{wr_note})"
    )
