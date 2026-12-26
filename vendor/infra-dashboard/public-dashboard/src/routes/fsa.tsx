import {useQuery} from '@tanstack/react-query';
import {createFileRoute} from '@tanstack/react-router';
import {Activity, CircleAlert, CircleCheck, CircleDashed, Clock3, ExternalLink, LoaderCircle, RefreshCw} from 'lucide-react';

type WorkflowState = 'healthy' | 'failed' | 'degraded' | 'running' | 'queued' | 'unknown';
type Snapshot = {
  observed_at: string;
  repository: string;
  mode: 'read-only';
  sources: Array<{
    id: string;
    role: string;
    state: WorkflowState;
    latest_run: null | {
      id: number | null;
      name: string | null;
      state: WorkflowState;
      url: string | null;
      head_sha: string | null;
      updated_at: string | null;
    };
  }>;
  quota: {state: string; remaining: number | null; limit: number | null; reset_at: string | null};
  capabilities: {observe: boolean; configure: boolean; dispatch: boolean};
};

export const Route = createFileRoute('/fsa')({
  component: FsaDashboardPage,
  head: () => ({meta: [{title: 'FSA Operations | Infrastructure Dashboard'}]}),
});

async function loadSnapshot(): Promise<Snapshot> {
  const response = await fetch('/api/fsa/snapshot', {headers: {Accept: 'application/json'}});
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || `Dashboard snapshot unavailable (${response.status})`);
  }
  return response.json();
}

const stateStyles: Record<WorkflowState, string> = {
  healthy: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300',
  failed: 'border-red-500/30 bg-red-500/10 text-red-700 dark:text-red-300',
  degraded: 'border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300',
  running: 'border-sky-500/30 bg-sky-500/10 text-sky-700 dark:text-sky-300',
  queued: 'border-blue-500/30 bg-blue-500/10 text-blue-700 dark:text-blue-300',
  unknown: 'border-border bg-muted text-muted-foreground',
};

function StateIcon({state}: {state: WorkflowState}) {
  if (state === 'healthy') return <CircleCheck className="size-4" aria-hidden="true" />;
  if (state === 'failed') return <CircleAlert className="size-4" aria-hidden="true" />;
  if (state === 'running') return <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />;
  if (state === 'queued') return <Clock3 className="size-4" aria-hidden="true" />;
  if (state === 'degraded') return <Activity className="size-4" aria-hidden="true" />;
  return <CircleDashed className="size-4" aria-hidden="true" />;
}

function FsaDashboardPage() {
  const {data, error, isLoading, isFetching, refetch} = useQuery({
    queryFn: loadSnapshot,
    queryKey: ['fsa-dashboard-snapshot'],
    refetchInterval: 60_000,
    retry: 1,
    staleTime: 30_000,
  });

  return (
    <main className="container mx-auto space-y-6 p-4 sm:p-6 md:p-8">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <p className="text-sm font-medium text-muted-foreground">Agnostic KCM Dashboard Engine</p>
          <h1 className="text-2xl font-semibold tracking-tight">FSA Operations</h1>
          <p className="text-sm text-muted-foreground">Read-only workflow health, runner telemetry and API quota.</p>
        </div>
        <button
          className="inline-flex items-center gap-2 rounded-md border px-3 py-2 text-sm font-medium hover:bg-accent disabled:cursor-not-allowed disabled:opacity-50"
          disabled={isFetching}
          onClick={() => void refetch()}
          type="button"
        >
          <RefreshCw className={`size-4 ${isFetching ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </header>

      {isLoading && <p className="text-sm text-muted-foreground" role="status">Loading FSA workflow telemetry…</p>}
      {error && (
        <section className="rounded-md border border-amber-500/40 bg-amber-500/5 p-4" role="alert">
          <h2 className="font-medium">FSA snapshot unavailable</h2>
          <p className="mt-1 text-sm text-muted-foreground">{error.message}</p>
          <p className="mt-2 text-sm text-muted-foreground">Configure a server-side read-only GitHub token for the dashboard service. The token is never sent to the browser.</p>
        </section>
      )}

      {data && (
        <>
          <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="FSA summary">
            <SummaryCard label="Workflow sources" value={String(data.sources.length)} detail="Registered FSA workflows" />
            <SummaryCard label="Healthy" value={String(data.sources.filter(source => source.state === 'healthy').length)} detail="Fresh successful runs" />
            <SummaryCard label="Needs attention" value={String(data.sources.filter(source => ['failed', 'degraded'].includes(source.state)).length)} detail="Failed or degraded" />
            <SummaryCard label="Core API quota" value={data.quota.remaining === null ? 'Unknown' : data.quota.remaining.toLocaleString()} detail={data.quota.limit === null ? 'Remaining requests' : `of ${data.quota.limit.toLocaleString()} remaining`} />
          </section>

          <section className="overflow-hidden rounded-lg border">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
              <div>
                <h2 className="font-semibold">Workflow telemetry</h2>
                <p className="text-xs text-muted-foreground">{data.repository}</p>
              </div>
              <span className="rounded-md border px-2 py-1 text-xs text-muted-foreground">Observe only</span>
            </div>
            <ul className="divide-y">
              {data.sources.map(source => (
                <li className="flex flex-wrap items-center justify-between gap-3 px-4 py-3" key={source.id}>
                  <div className="min-w-0">
                    <p className="font-medium">{source.id}</p>
                    <p className="text-xs text-muted-foreground">{source.role}</p>
                    {source.latest_run?.updated_at && (
                      <p className="mt-1 text-xs text-muted-foreground">Updated {new Date(source.latest_run.updated_at).toLocaleString()}</p>
                    )}
                  </div>
                  <div className="flex items-center gap-3">
                    <span className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs font-medium capitalize ${stateStyles[source.state]}`}>
                      <StateIcon state={source.state} />
                      {source.state}
                    </span>
                    {source.latest_run?.url && (
                      <a className="inline-flex items-center gap-1 text-sm text-primary hover:underline" href={source.latest_run.url} rel="noreferrer" target="_blank">
                        Run <ExternalLink className="size-3" />
                      </a>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </section>

          <p className="text-xs text-muted-foreground">
            Snapshot observed {new Date(data.observed_at).toLocaleString()}. Stale or unavailable observations remain unknown. Configure and dispatch are disabled.
          </p>
        </>
      )}
    </main>
  );
}

function SummaryCard({label, value, detail}: {label: string; value: string; detail: string}) {
  return (
    <section className="rounded-lg border bg-card p-4">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      <p className="mt-1 text-xs text-muted-foreground">{detail}</p>
    </section>
  );
}
