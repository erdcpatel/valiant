import { describe, expect, it } from 'vitest';
import { applyStepFinished, applyStepStarted, mergeRunSnapshot } from './liveRunState';
import { StepResult, WorkflowRun } from '../../types';

function makeRun(steps: Partial<StepResult>[], status: WorkflowRun['status'] = 'running'): WorkflowRun {
  return {
    id: 'run_123',
    workflow_name: 'parallel_10',
    status,
    success: status === 'completed',
    steps: steps.map((s, idx) => ({
      name: s.name || `Step ${idx + 1}`,
      order: s.order ?? idx + 1,
      status: s.status ?? 'pending',
      success: s.success ?? false,
      skipped: s.skipped ?? false,
      reused: s.reused ?? false,
      time_taken: s.time_taken ?? 0,
      message: s.message ?? '',
      tags: [],
      requires: [],
      logs: [],
      ...s,
    })) as StepResult[],
    total_steps: steps.length,
    executed_steps: 0,
    successful_steps: 0,
    failed_steps: 0,
    skipped_steps: 0,
    total_time: 0,
    inputs: {},
    context: {},
    started_at: '2026-01-01T00:00:00Z',
  };
}

describe('liveRunState parallel race-condition guards', () => {
  it('appends parallel step_started events even before run_started/getRun populates steps', () => {
    let run = applyStepStarted(null, 'run_123', 'Parallel 1', 1);
    run = applyStepStarted(run, 'run_123', 'Parallel 2', 2);
    run = applyStepStarted(run, 'run_123', 'Parallel 3', 3);

    expect(run.steps.map((s) => s.name)).toEqual(['Parallel 1', 'Parallel 2', 'Parallel 3']);
    expect(run.steps.every((s) => s.status === 'running')).toBe(true);
  });

  it('keeps other 9 parallel steps running and activeStep non-null when 1 finishes first', () => {
    const names = Array.from({ length: 10 }, (_, i) => `Worker ${i + 1}`);
    let run: WorkflowRun | null = makeRun(names.map((name, i) => ({ name, order: i + 1, status: 'pending' })));
    for (const [i, name] of names.entries()) {
      run = applyStepStarted(run, 'run_123', name, i + 1);
    }

    const { nextRun, nextActiveStep } = applyStepFinished(run, 'run_123', 'Worker 3', {
      name: 'Worker 3',
      order: 3,
      status: 'success',
      success: true,
      executed: true,
      skipped: false,
      time_taken: 2.0,
      message: 'done',
    } as StepResult);

    expect(nextRun.steps.find((s) => s.name === 'Worker 3')?.status).toBe('success');
    const stillRunning = nextRun.steps.filter((s) => s.status === 'running');
    expect(stillRunning).toHaveLength(9);
    expect(nextActiveStep).toBe('Worker 1');
  });

  it('does not let a stale pending REST snapshot overwrite live WebSocket step updates', () => {
    const livePrev = makeRun([
      { name: 'Worker 1', status: 'success', success: true },
      { name: 'Worker 2', status: 'running' },
      { name: 'Worker 3', status: 'pending' },
    ]);
    const staleDbSnapshot = makeRun([
      { name: 'Worker 1', status: 'pending' },
      { name: 'Worker 2', status: 'pending' },
      { name: 'Worker 3', status: 'pending' },
    ]);

    const merged = mergeRunSnapshot(livePrev, staleDbSnapshot);
    expect(merged.steps.map((s) => s.status)).toEqual(['success', 'running', 'pending']);
  });
});
