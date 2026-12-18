import { StepResult, WorkflowRun } from '../../types';

/**
 * Merge a REST snapshot into the current live run state without letting a stale
 * 'pending' DB record overwrite live WebSocket step transitions while running.
 */
export function mergeRunSnapshot(prev: WorkflowRun | null, data: WorkflowRun): WorkflowRun {
  if (!prev) return data;
  let mergedSteps = data.steps && data.steps.length > 0 ? data.steps : prev.steps;
  if (data.status === 'running' && prev.steps && prev.steps.length > 0 && mergedSteps.length > 0) {
    const prevMap = new Map(prev.steps.map((s) => [s.name, s]));
    mergedSteps = mergedSteps.map((s) => {
      const live = prevMap.get(s.name);
      if (live && s.status === 'pending' && live.status !== 'pending') {
        return live;
      }
      return s;
    });
  }
  return {
    ...data,
    steps: mergedSteps,
  };
}

/**
 * Apply a `step_started` WebSocket event to the run state, appending the step if it
 * has not yet been populated by `run_started` or the REST snapshot.
 */
export function applyStepStarted(
  prev: WorkflowRun | null,
  runId: string,
  stepName: string,
  order?: number
): WorkflowRun {
  if (!prev) {
    return {
      id: runId,
      workflow_name: 'Workflow',
      status: 'running',
      success: false,
      steps: [{ name: stepName, status: 'running', order: order ?? 1 } as any],
      total_steps: 1,
      executed_steps: 0,
      successful_steps: 0,
      failed_steps: 0,
      skipped_steps: 0,
      total_time: 0,
      inputs: {},
      context: {},
      started_at: new Date().toISOString(),
    };
  }
  const exists = prev.steps.some((s) => s.name === stepName);
  const updatedSteps = exists
    ? prev.steps.map((s) => (s.name === stepName ? { ...s, status: 'running' as const } : s))
    : [
        ...prev.steps,
        { name: stepName, status: 'running', order: order ?? prev.steps.length + 1 } as any,
      ];
  return {
    ...prev,
    steps: updatedSteps,
  };
}

/**
 * Apply a `step_finished` WebSocket event and return the updated run plus the next
 * active running step name (keeping parallel running steps active until all finish).
 */
export function applyStepFinished(
  prev: WorkflowRun | null,
  runId: string,
  stepName: string | undefined,
  stepData: StepResult
): { nextRun: WorkflowRun; nextActiveStep: string | null } {
  if (!prev) {
    return {
      nextActiveStep: null,
      nextRun: {
        id: runId,
        workflow_name: 'Workflow',
        status: 'running',
        success: false,
        steps: [stepData],
        total_steps: 1,
        executed_steps: stepData.executed ? 1 : 0,
        successful_steps: stepData.success ? 1 : 0,
        failed_steps: stepData.status === 'failed' ? 1 : 0,
        skipped_steps: stepData.skipped ? 1 : 0,
        total_time: stepData.time_taken || 0,
        inputs: {},
        context: stepData.context_snapshot || {},
        started_at: new Date().toISOString(),
      },
    };
  }

  const targetName = stepName || stepData.name;
  const exists = prev.steps.some((s) => s.name === targetName);
  const updatedSteps = exists
    ? prev.steps.map((s) => (s.name === targetName ? { ...s, ...stepData } : s))
    : [...prev.steps, stepData];

  const stillRunning = updatedSteps.find((s) => s.status === 'running');
  const successCount = updatedSteps.filter((s) => s.status === 'success').length;
  const failCount = updatedSteps.filter((s) => s.status === 'failed').length;

  return {
    nextActiveStep: stillRunning ? stillRunning.name : null,
    nextRun: {
      ...prev,
      steps: updatedSteps,
      successful_steps: successCount,
      failed_steps: failCount,
      context: stepData.context_snapshot
        ? { ...prev.context, ...stepData.context_snapshot }
        : prev.context,
    },
  };
}
