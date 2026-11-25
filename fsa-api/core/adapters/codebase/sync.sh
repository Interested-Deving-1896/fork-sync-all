#!/usr/bin/env bash
# POST /api/fsa/codebase/sync
# Triggers a sync of this FSA instance's codebase from the source deployment.
# On the source instance: no-op (already authoritative).
# On GitHub mirrors: dispatches sync-fsa-forks.yml workflow_dispatch.
# On GitLab mirrors: triggers a pipeline on the mirror project.
#
# Body (JSON):
#   { "dry_run": false, "force": false }
source "$(dirname "${BASH_SOURCE[0]}")/../../lib/fsa-adapter.sh"

# Until this route is integrated with the canonical Global Authorization Gate,
# omitted dry_run means read-only and explicit live execution is denied.
DRY_RUN="${BODY_dry_run:-true}"
FORCE="${BODY_force:-false}"
DEPLOYMENTS_FILE="${_FSA_ROOT}/config/fsa-deployments.yml"

# Reject malformed controls before quota checks, target discovery, or any
# provider-facing code. Only canonical JSON boolean spellings are accepted.
case "$DRY_RUN" in
    true|false) ;;
    *)
        printf '%s\\n' '{"ok":false,"error":"dry_run must be true or false","code":400}'
        exit 1
        ;;
esac
case "$FORCE" in
    true|false) ;;
    *)
        printf '%s\\n' '{"ok":false,"error":"force must be true or false","code":400}'
        exit 1
        ;;
esac

# No live codebase-sync request is permitted until the canonical global gate
# and final writer-boundary revalidation are wired into this route.
if [[ "$DRY_RUN" == "false" ]]; then
    printf '%s\\n' '{"ok":false,"action":"blocked","reason":"global_authorization_gate_unavailable","message":"Live codebase sync is disabled until the canonical Global Authorization Gate is integrated","code":403}'
    exit 1
fi

# A read-only request is never promoted to a write by force.
if [[ "$DRY_RUN" == "true" && "$FORCE" == "true" ]]; then
    printf '%s\\n' '{"ok":true,"node_position":"unresolved","dry_run":true,"force":true,"action":"dry_run","dispatch_suppressed":true,"message":"dry_run takes precedence over force; no workflow or pipeline was dispatched"}'
    exit 0
fi

fsa_quota_check 30 || exit 0

# Detect which node we are
NODE_POSITION="${FSA_CHAIN_POSITION:-}"
if [[ -z "$NODE_POSITION" ]]; then
  REPO="${GITHUB_REPOSITORY:-}"
  if [[ "$REPO" == "Interested-Deving-1896/fork-sync-all" ]]; then
    NODE_POSITION="source"
  elif [[ -n "${FSA_UPSTREAM_OWNER:-}" ]]; then
    NODE_POSITION="mirror"
  else
    NODE_POSITION="downstream-fork"
  fi
fi

python3 - << PYEOF
import yaml, json, os, sys, urllib.request, urllib.error

dry_run       = '$DRY_RUN' == 'true'
force         = '$FORCE' == 'true'
node_position = '$NODE_POSITION'
gh_token      = '$GH_TOKEN'
gitlab_token  = os.environ.get('GITLAB_TOKEN', '')
fsa_repo      = '$FSA_REPO'
fsa_root      = '$_FSA_ROOT'

result = {
    'ok': True,
    'node_position': node_position,
    'dry_run': dry_run,
    'action': None,
    'message': None,
}

if node_position == 'source':
    result['action'] = 'none'
    result['message'] = 'This is the source instance — already authoritative. No sync needed.'

elif node_position in ('mirror', 'downstream-fork'):
    # Always dispatch on the SOURCE repo — sync-fsa-forks.yml and ota-self-update.yml
    # only exist there. The source workflow then pushes the update to this mirror.
    owner, repo = 'Interested-Deving-1896', 'fork-sync-all'

    self_update_wf = os.path.join(fsa_root, '.github/workflows/ota-self-update.yml')
    sync_fsa_wf    = os.path.join(fsa_root, '.github/workflows/sync-fsa-forks.yml')

    if force:
        wf_file = 'critical-deploy-gitlab.yml'
        wf_inputs = {'push_to_gitlab': 'true', 'clear_pipelines': 'false',
                     'pause_schedules': 'false', 'resume_schedules': 'false',
                     'trigger_pipeline': 'true'}
    elif os.path.exists(self_update_wf):
        wf_file = 'ota-self-update.yml'
        wf_inputs = {'force': str(force).lower()}
    else:
        wf_file = 'sync-fsa-forks.yml'
        wf_inputs = {'dry_run': str(dry_run).lower()}

    if dry_run:
        result['action'] = 'dry_run'
        result['message'] = f'Would dispatch {wf_file} on {owner}/{repo}'
        result['would_dispatch'] = wf_file
        result['would_inputs'] = wf_inputs
    else:
        # Defensive unreachable branch: shell guard above must block live mode.
        result['ok'] = False
        result['action'] = 'blocked'
        result['reason'] = 'global_authorization_gate_unavailable'
        result['message'] = 'Live codebase sync is disabled until the canonical Global Authorization Gate is integrated.'
else:
    result['action'] = 'none'
    result['message'] = f'Unknown node position: {node_position}'

print(json.dumps(result, indent=2))
PYEOF
