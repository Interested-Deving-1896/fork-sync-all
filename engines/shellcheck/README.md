# ShellCheck Engine

The ShellCheck Engine is Fork-Sync-All's shell-language quality and diagnostics component.

## First implementation

- Discovers tracked .sh and .bash files plus tracked extensionless files with recognized shell shebangs.
- Uses NUL-delimited Git file discovery and deterministic ordering.
- Skips symlinks and never modifies source files.
- Runs ShellCheck with configurable severity and exclusions.
- Writes a versioned JSON report and Markdown findings summary.
- Distinguishes engine/tool errors from ordinary findings.
- Supports optional --fail-on-findings. Initial CI leaves this disabled while the existing backlog is measured.

## Run locally

    python3 engines/shellcheck/shellcheck_engine.py --json-report build/shellcheck.json --markdown-report build/shellcheck.md
    python3 -m unittest discover -s tests -p 'test_shellcheck_engine.py' -v

Install ShellCheck separately (Debian/Ubuntu: sudo apt-get install shellcheck).

## Safety and rollout

This engine is diagnostic and read-only. It does not apply fixes, suppress rules, or change severity. Existing findings should be captured as a baseline; subsequent rollout can fail on newly introduced findings after baseline and changed-file comparison are implemented and reviewed.

The first version scans tracked shell source files. Embedded shell in workflow YAML, generated scripts, and remote repositories require dedicated extraction and provider adapters; they are not claimed as covered by this initial scanner.
