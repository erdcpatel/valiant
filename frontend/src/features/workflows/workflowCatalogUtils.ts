import { WorkflowRun, WorkflowSchema } from '../../types';

export type CatalogViewMode = 'grid' | 'list';

/**
 * Sort workflows so pinned IDs appear first while preserving original relative order.
 */
export function sortWorkflowsWithPins(
  workflows: WorkflowSchema[],
  pinnedIds: string[]
): WorkflowSchema[] {
  if (!pinnedIds.length) return workflows;
  const pinnedSet = new Set(pinnedIds);
  const pinned: WorkflowSchema[] = [];
  const unpinned: WorkflowSchema[] = [];
  for (const wf of workflows) {
    if (pinnedSet.has(wf.id)) {
      pinned.push(wf);
    } else {
      unpinned.push(wf);
    }
  }
  return [...pinned, ...unpinned];
}

/**
 * Build a map from workflow_name (workflow ID) to its most recent run.
 */
export function buildLastRunMap(recentRuns: WorkflowRun[]): Record<string, WorkflowRun> {
  const map: Record<string, WorkflowRun> = {};
  for (const run of recentRuns) {
    if (!run.workflow_name) continue;
    const existing = map[run.workflow_name];
    if (!existing) {
      map[run.workflow_name] = run;
      continue;
    }
    const existingTime = Date.parse(existing.started_at || '') || 0;
    const runTime = Date.parse(run.started_at || '') || 0;
    if (runTime > existingTime) {
      map[run.workflow_name] = run;
    }
  }
  return map;
}

/**
 * Format an ISO timestamp as a compact relative time label (e.g. "2h ago").
 */
export function formatRelativeTime(isoString?: string | null, nowMs: number = Date.now()): string {
  if (!isoString) return 'Never';
  const ts = Date.parse(isoString);
  if (Number.isNaN(ts)) return 'Unknown';
  const diffSec = Math.max(0, Math.floor((nowMs - ts) / 1000));
  if (diffSec < 60) return 'just now';
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDays = Math.floor(diffHr / 24);
  if (diffDays < 30) return `${diffDays}d ago`;
  return new Date(ts).toLocaleDateString();
}
