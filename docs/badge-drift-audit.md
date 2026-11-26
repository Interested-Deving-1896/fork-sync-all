# README badge drift audit

The badge drift auditor is a local, report-only tool. It compares Markdown image badges in two README files and emits a deterministic JSON report. It does not access the network, edit files, dispatch workflows, or deploy badges.

## Run

From the repository root:

```sh
python3 scripts/badge_drift_audit.py README.md ../Interested-Deving-1896/README.md \
  --left-label fork-sync-all \
  --right-label profile
```

Replace the paths with the two local README files you want to compare. The output includes each target's badge inventory, shared image URLs, repository-specific badges, workflow badge identifiers, and badges whose wording merits semantic review.

To save the report without changing either README:

```sh
python3 scripts/badge_drift_audit.py path/to/first/README.md path/to/second/README.md \
  --left-label first --right-label second > badge-drift-report.json
```

## Interpretation

- Workflow status badges are repository- and workflow-specific. Do not copy a badge from one repository into another and assume it reports the second repository's state.
- A green workflow badge reports the workflow's run status; it does not prove that a Pages site or published artifact is reachable or current.
- Wording such as “certified”, “compliant”, or “verified” is flagged for human review. The flag is not a verdict that the claim is false. Require target-specific evidence before presenting a certification claim.
- Badge matching currently uses exact image URL equality. This first version inventories linked Markdown badges; it is not a complete Markdown parser and does not resolve reference-style links or HTML image markup.

## Safety and scope

The tool is intentionally local and report-only. It has no remote fetch, write, dispatch, deployment, or credential functionality. It is an initial audit primitive for [FSA issue #1005](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1005), not the complete provider-neutral Badge Management Engine.
