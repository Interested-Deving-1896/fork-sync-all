import {existsSync, statSync} from 'node:fs';
import {dirname, extname, resolve, sep} from 'node:path';
import {fileURLToPath} from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const clientDir = resolve(here, 'dist');
const indexFile = resolve(clientDir, 'index.html');
const port = Number(process.env.PORT ?? 3000);
const hostname = process.env.HOSTNAME ?? '0.0.0.0';
const workflowSources = [
  {id: 'readme-subsystem-status', role: 'dashboard-health', file: 'readme-subsystem-status.yml'},
  {id: 'pipeline-telemetry', role: 'pipeline-observability', file: 'pipeline-telemetry.yml'},
  {id: 'runner-status', role: 'runner-capacity', file: 'runner-status.yml'},
  {id: 'workflow-completion-router', role: 'workflow-orchestration', file: 'workflow-completion-router.yml'},
  {id: 'quota-monitor', role: 'quota-and-run-monitoring', file: 'quota-monitor.yml'},
  {id: 'setup-dashboard-vars', role: 'dashboard-configuration', file: 'setup-dashboard-vars.yml'},
];
const snapshotCache = new Map();
const apiBase = 'https://api.github.com';

function normalizeRun(run, now = Date.now()) {
  const updatedAt = run.updated_at ? Date.parse(run.updated_at) : NaN;
  const stale = !Number.isFinite(updatedAt) || now - updatedAt > 2 * 60 * 60 * 1000;
  let state = run.status === 'completed'
    ? run.conclusion === 'success' ? 'healthy' : run.conclusion === 'failure' ? 'failed' : 'degraded'
    : run.status === 'in_progress' ? 'running'
      : ['queued', 'waiting', 'pending', 'requested'].includes(run.status) ? 'queued' : 'unknown';
  if (stale) state = 'unknown';
  return {
    id: run.id ?? null,
    name: run.name ?? null,
    state,
    provider_status: run.status ?? 'unknown',
    provider_conclusion: run.conclusion ?? null,
    url: run.html_url ?? null,
    head_sha: run.head_sha ?? null,
    branch: run.head_branch ?? null,
    event: run.event ?? null,
    created_at: run.created_at ?? null,
    updated_at: run.updated_at ?? null,
    stale,
  };
}

async function githubGet(path, token) {
  const response = await fetch(`${apiBase}${path}`, {
    headers: {
      Accept: 'application/vnd.github+json',
      Authorization: `Bearer ${token}`,
      'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'fsa-agnostic-kcm-dashboard',
    },
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) throw new Error(`GitHub API returned ${response.status}`);
  return response.json();
}

async function buildFsaSnapshot(repository, token) {
  const now = new Date();
  const sources = await Promise.all(workflowSources.map(async source => {
    try {
      const payload = await githubGet(
        `/repos/${repository}/actions/workflows/${source.file}/runs?per_page=1`,
        token
      );
      const latest = payload.workflow_runs?.[0] ? normalizeRun(payload.workflow_runs[0], now.getTime()) : null;
      return {
        id: source.id,
        role: source.role,
        source_workflow: `.github/workflows/${source.file}`,
        state: latest?.state ?? 'unknown',
        latest_run: latest,
        error: null,
      };
    } catch {
      return {
        id: source.id,
        role: source.role,
        source_workflow: `.github/workflows/${source.file}`,
        state: 'unknown',
        latest_run: null,
        error: 'provider_unavailable',
      };
    }
  }));

  let quota = {state: 'unknown', remaining: null, limit: null, reset_at: null};
  try {
    const payload = await githubGet('/rate_limit', token);
    const core = payload.resources?.core ?? {};
    quota = {
      state: Number.isInteger(core.remaining) && core.remaining > 0 ? 'healthy' : 'unknown',
      remaining: core.remaining ?? null,
      limit: core.limit ?? null,
      reset_at: Number.isFinite(core.reset) ? new Date(core.reset * 1000).toISOString() : null,
    };
  } catch {
    quota = {state: 'unknown', remaining: null, limit: null, reset_at: null};
  }

  return {
    schema_version: 1,
    engine: 'agnostic-kcm-dashboard',
    mode: 'read-only',
    repository,
    observed_at: now.toISOString(),
    sources,
    quota,
    capabilities: {observe: true, configure: false, dispatch: false},
  };
}

async function handleFsaSnapshot(request) {
  if (request.method !== 'GET') {
    return Response.json({error: 'method_not_allowed'}, {status: 405, headers: {Allow: 'GET', 'Cache-Control': 'no-store'}});
  }
  const token = process.env.FSA_DASHBOARD_GITHUB_TOKEN || process.env.GH_TOKEN || process.env.GITHUB_TOKEN;
  if (!token) {
    return Response.json({error: 'read_only_provider_token_not_configured'}, {status: 503, headers: {'Cache-Control': 'no-store'}});
  }
  const repository = process.env.FSA_DASHBOARD_REPOSITORY;
  if (!repository) {
    return Response.json({error: 'repository_configuration_required'}, {status: 503, headers: {'Cache-Control': 'no-store'}});
  }
  if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repository)) {
    return Response.json({error: 'invalid_repository_configuration'}, {status: 500, headers: {'Cache-Control': 'no-store'}});
  }
  const cached = snapshotCache.get(repository);
  if (cached && Date.now() - cached.cachedAt < 60_000) {
    return Response.json(cached.value, {headers: {'Cache-Control': 'no-store', 'X-FSA-Snapshot-Cache': 'HIT'}});
  }
  try {
    const value = await buildFsaSnapshot(repository, token);
    snapshotCache.set(repository, {cachedAt: Date.now(), value});
    return Response.json(value, {headers: {'Cache-Control': 'no-store', 'X-FSA-Snapshot-Cache': 'MISS'}});
  } catch {
    return Response.json({error: 'snapshot_provider_unavailable'}, {status: 502, headers: {'Cache-Control': 'no-store'}});
  }
}

Bun.serve({
  development: false,
  async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname === '/api/fsa/snapshot') return handleFsaSnapshot(request);
    if (request.method !== 'GET' && request.method !== 'HEAD') {
      return new Response('Method Not Allowed', {status: 405, headers: {Allow: 'GET, HEAD'}});
    }

    let pathname;
    try {
      pathname = decodeURIComponent(url.pathname);
    } catch {
      return new Response('Bad Request', {status: 400});
    }
    const filePath = resolve(clientDir, `.${pathname}`);
    if ((filePath === clientDir || filePath.startsWith(`${clientDir}${sep}`)) && existsSync(filePath)) {
      const stats = statSync(filePath);
      if (stats.isFile()) return new Response(Bun.file(filePath));
    }
    if (extname(pathname)) return new Response('Not Found', {status: 404});
    if (!existsSync(indexFile)) return new Response('Dashboard build is missing', {status: 503});
    return new Response(Bun.file(indexFile), {headers: {'Cache-Control': 'no-cache'}});
  },
  hostname,
  port,
});

console.log(`Dashboard listening on http://${hostname}:${port}`);
