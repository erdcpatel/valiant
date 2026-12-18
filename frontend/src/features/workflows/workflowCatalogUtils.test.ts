import { describe, expect, it } from 'vitest';
import {
  buildLastRunMap,
  formatRelativeTime,
  sortWorkflowsWithPins,
} from './workflowCatalogUtils';
import { WorkflowRun, WorkflowSchema } from '../../types';

const makeWf = (id: string): WorkflowSchema =>
  ({
    id,
    name: id,
    description: '',
    version: '1.0.0',
    tags: [],
    inputs: [],
    steps: [],
  }) as unknown as WorkflowSchema;

describe('workflowCatalogUtils', () => {
  it('places pinned workflows first while keeping relative order', () => {
    const wfs = [makeWf('alpha'), makeWf('beta'), makeWf('gamma'), makeWf('delta')];
    const sorted = sortWorkflowsWithPins(wfs, ['delta', 'beta']);
    expect(sorted.map((w) => w.id)).toEqual(['beta', 'delta', 'alpha', 'gamma']);
  });

  it('picks the latest run per workflow in buildLastRunMap', () => {
    const runs = [
      { id: 'r1', workflow_name: 'sync', started_at: '2026-12-18T10:00:00Z', status: 'failed' },
      { id: 'r2', workflow_name: 'sync', started_at: '2026-12-18T12:00:00Z', status: 'completed' },
      { id: 'r3', workflow_name: 'audit', started_at: '2026-12-18T11:00:00Z', status: 'completed' },
    ] as WorkflowRun[];

    const map = buildLastRunMap(runs);
    expect(map.sync.id).toBe('r2');
    expect(map.sync.status).toBe('completed');
    expect(map.audit.id).toBe('r3');
  });

  it('formats compact relative times', () => {
    const now = Date.parse('2026-12-18T12:00:00Z');
    expect(formatRelativeTime(null, now)).toBe('Never');
    expect(formatRelativeTime('2026-12-18T11:59:30Z', now)).toBe('just now');
    expect(formatRelativeTime('2026-12-18T11:45:00Z', now)).toBe('15m ago');
    expect(formatRelativeTime('2026-12-18T09:00:00Z', now)).toBe('3h ago');
    expect(formatRelativeTime('2026-12-16T12:00:00Z', now)).toBe('2d ago');
  });
});
