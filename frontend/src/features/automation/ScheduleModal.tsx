import React, { useState, useEffect, useMemo } from 'react';
import {
  Calendar,
  CheckCircle2,
  AlertCircle,
  Code2,
  Sliders,
  AlertTriangle,
} from 'lucide-react';
import { AccessibleModal } from '../../shared/components/AccessibleModal';
import { DynamicInputForm } from '../workflows/DynamicInputForm';
import { createSchedule, updateSchedule, validateCron } from '../../api';
import { ScheduleConfig, WorkflowSchema } from '../../types';
import {
  CadenceMode,
  INTERVAL_PRESETS,
  WEEKDAY_OPTIONS,
  buildCronFromSimpleCadence,
  buildScheduleInitialInputs,
  parseCronToSimpleCadence,
  sanitizeInputsForSchedule,
  suggestScheduleName,
} from './scheduleUtils';

interface ScheduleModalProps {
  isOpen: boolean;
  onClose: () => void;
  workflows: Record<string, WorkflowSchema>;
  activeEnvironment: string;
  initialWorkflowName?: string;
  initialInputs?: Record<string, any>;
  initialName?: string;
  editingSchedule?: ScheduleConfig | null;
  onCreated?: (schedule: ScheduleConfig) => void;
  onUpdated?: (schedule: ScheduleConfig) => void;
}

export const ScheduleModal: React.FC<ScheduleModalProps> = (props) => {
  if (!props.isOpen) return null;
  return (
    <ScheduleModalContent
      key={`${props.editingSchedule?.id || props.initialWorkflowName || 'default'}:${props.activeEnvironment}`}
      {...props}
    />
  );
};

const ScheduleModalContent: React.FC<ScheduleModalProps> = ({
  isOpen,
  onClose,
  workflows,
  activeEnvironment,
  initialWorkflowName,
  initialInputs,
  initialName,
  editingSchedule,
  onCreated,
  onUpdated,
}) => {
  const isEditing = Boolean(editingSchedule);
  const allWorkflows = useMemo(() => Object.values(workflows), [workflows]);
  const hasCustomWorkflows = useMemo(
    () => allWorkflows.some((w) => !w.is_default),
    [allWorkflows]
  );

  const initialContext = useMemo(() => {
    const requestedWfId = editingSchedule?.workflow_name || initialWorkflowName;
    const requestedWf = requestedWfId ? workflows[requestedWfId] : undefined;
    const shouldShowTemplates = Boolean(requestedWf?.is_default) || !hasCustomWorkflows;
    const candidateList = shouldShowTemplates
      ? allWorkflows
      : allWorkflows.filter((w) => !w.is_default);
    const chosenWf = requestedWf || candidateList[0] || allWorkflows[0];
    const chosenId = chosenWf?.id || requestedWfId || '';
    const sourceInputs = editingSchedule ? editingSchedule.inputs : initialInputs;
    const { cleanedInputs, strippedKeys } = sanitizeInputsForSchedule(sourceInputs, chosenWf);
    const merged = buildScheduleInitialInputs(chosenWf, cleanedInputs);
    const cadence = editingSchedule
      ? parseCronToSimpleCadence(editingSchedule.cron_expression)
      : {
          mode: 'daily' as CadenceMode,
          timeHHMM: '09:00',
          intervalCron: '*/15 * * * *',
          weekdays: [1, 2, 3, 4, 5],
          customCron: '0 9 * * *',
        };
    return {
      shouldShowTemplates,
      chosenId,
      autoName:
        editingSchedule?.name ||
        initialName ||
        suggestScheduleName(chosenWf?.name || chosenId, 'daily'),
      strippedKeys,
      merged,
      cadence,
    };
  }, [
    allWorkflows,
    editingSchedule,
    hasCustomWorkflows,
    initialInputs,
    initialName,
    initialWorkflowName,
    workflows,
  ]);

  const [showTemplates, setShowTemplates] = useState<boolean>(initialContext.shouldShowTemplates);
  const visibleWorkflows = useMemo(() => {
    if (showTemplates || !hasCustomWorkflows) return allWorkflows;
    return allWorkflows.filter((w) => !w.is_default);
  }, [allWorkflows, hasCustomWorkflows, showTemplates]);

  const [schedWorkflow, setSchedWorkflow] = useState<string>(initialContext.chosenId);
  const [schedName, setSchedName] = useState<string>(initialContext.autoName);
  const [nameEditedManually, setNameEditedManually] = useState<boolean>(
    Boolean(editingSchedule || initialName)
  );

  // Cadence builder state
  const [cadenceMode, setCadenceMode] = useState<CadenceMode>(initialContext.cadence.mode);
  const [timeHHMM, setTimeHHMM] = useState<string>(initialContext.cadence.timeHHMM);
  const [intervalCron, setIntervalCron] = useState<string>(initialContext.cadence.intervalCron);
  const [weekdays, setWeekdays] = useState<number[]>(initialContext.cadence.weekdays);
  const [customCron, setCustomCron] = useState<string>(initialContext.cadence.customCron);

  // Inputs state (DynamicInputForm + synced Raw JSON toggle)
  const [formValues, setFormValues] = useState<Record<string, any>>(initialContext.merged);
  const [rawJsonMode, setRawJsonMode] = useState<boolean>(false);
  const [rawJsonText, setRawJsonText] = useState<string>(() =>
    JSON.stringify(initialContext.merged, null, 2)
  );
  const [strippedSecrets, setStrippedSecrets] = useState<string[]>(initialContext.strippedKeys);

  // Validation & submission state
  const [cronValidation, setCronValidation] = useState<{
    valid: boolean;
    human_description?: string;
    next_runs?: string[];
    error?: string;
  } | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);

  const selectedWorkflow = workflows[schedWorkflow];

  const effectiveCron = useMemo(
    () =>
      buildCronFromSimpleCadence({
        mode: cadenceMode,
        timeHHMM,
        intervalCron,
        weekdays,
        customCron,
      }),
    [cadenceMode, timeHHMM, intervalCron, weekdays, customCron]
  );

  // Live cron validation against backend
  useEffect(() => {
    if (!isOpen || !effectiveCron.trim()) return;
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const res = await validateCron(effectiveCron);
        if (!cancelled) setCronValidation(res);
      } catch {
        if (!cancelled) {
          setCronValidation({ valid: false, error: 'Unable to validate cron expression' });
        }
      }
    }, 200);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [isOpen, effectiveCron]);

  const handleWorkflowChange = (nextWfId: string) => {
    setSchedWorkflow(nextWfId);
    setModalError(null);
    setStrippedSecrets([]);
    const wf = workflows[nextWfId];
    if (!nameEditedManually) {
      setSchedName(suggestScheduleName(wf?.name || nextWfId, cadenceMode));
    }
    const initVals = buildScheduleInitialInputs(wf);
    setFormValues(initVals);
    setRawJsonText(JSON.stringify(initVals, null, 2));
  };

  const handleCadenceModeChange = (nextMode: CadenceMode) => {
    setCadenceMode(nextMode);
    if (!nameEditedManually && schedWorkflow) {
      setSchedName(suggestScheduleName(selectedWorkflow?.name || schedWorkflow, nextMode));
    }
    if (nextMode === 'custom') {
      setCustomCron(effectiveCron);
    }
  };

  const toggleWeekday = (day: number) => {
    setWeekdays((prev) => {
      if (prev.includes(day)) {
        return prev.length > 1 ? prev.filter((d) => d !== day) : prev;
      }
      return [...prev, day];
    });
  };

  const handleToggleJsonMode = () => {
    setModalError(null);
    if (!rawJsonMode) {
      setRawJsonText(JSON.stringify(formValues, null, 2));
      setRawJsonMode(true);
    } else {
      try {
        const parsed = rawJsonText.trim() ? JSON.parse(rawJsonText) : {};
        if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
          setModalError('Inputs JSON must be a JSON object (e.g. {"key": "value"}).');
          return;
        }
        setFormValues(parsed);
        setRawJsonMode(false);
      } catch {
        setModalError('Fix invalid JSON syntax before switching back to Form view.');
      }
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setModalError(null);

    if (!schedName.trim() || schedName.trim().length < 2) {
      setModalError('Please enter a schedule name (at least 2 characters).');
      return;
    }
    if (!schedWorkflow) {
      setModalError('Please select a target workflow.');
      return;
    }

    let finalInputs = formValues;
    if (rawJsonMode) {
      try {
        const parsed = rawJsonText.trim() ? JSON.parse(rawJsonText) : {};
        if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
          setModalError('Workflow inputs must be a JSON object.');
          return;
        }
        finalInputs = parsed;
      } catch {
        setModalError('Workflow inputs contain invalid JSON syntax.');
        return;
      }
    }

    // Validate required workflow inputs before calling API
    const missingRequired = (selectedWorkflow?.inputs || [])
      .filter((f) => f.required)
      .filter((f) => {
        const val = finalInputs[f.name];
        return val === undefined || val === null || String(val).trim() === '';
      });
    if (missingRequired.length > 0) {
      setModalError(
        `Missing required input(s): ${missingRequired.map((f) => f.label || f.name).join(', ')}`
      );
      return;
    }

    setSubmitting(true);
    try {
      if (editingSchedule) {
        const updated = await updateSchedule(editingSchedule.id, {
          name: schedName.trim(),
          workflow_name: schedWorkflow,
          cron_expression: effectiveCron,
          inputs: finalInputs,
          enabled: editingSchedule.enabled,
        });
        onUpdated?.(updated);
      } else {
        const created = await createSchedule({
          name: schedName.trim(),
          workflow_name: schedWorkflow,
          cron_expression: effectiveCron,
          inputs: finalInputs,
        });
        onCreated?.(created);
      }
      onClose();
    } catch (err: any) {
      setModalError(err?.message || (editingSchedule ? 'Failed to update schedule' : 'Failed to create schedule'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AccessibleModal
      isOpen={isOpen}
      onClose={onClose}
      ariaLabel={isEditing ? 'Edit Schedule' : 'Schedule Workflow'}
    >
      <div className="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-2xl shadow-2xl flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-800 shrink-0">
          <div className="flex items-center space-x-2.5">
            <div className="p-2 rounded-lg bg-sky-500/10 text-sky-400">
              <Calendar className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-lg font-bold text-white">
                {isEditing ? 'Edit Schedule' : 'Schedule Workflow'}
              </h3>
              <p className="text-xs text-slate-400">
                Runs in{' '}
                <span className="uppercase text-sky-400 font-mono">{activeEnvironment}</span>
              </p>
            </div>
          </div>
          <button
            type="button"
            aria-label="Close schedule modal"
            onClick={onClose}
            className="text-slate-400 hover:text-slate-200 text-lg"
          >
            ✕
          </button>
        </div>

        {/* Body */}
        <form onSubmit={handleSubmit} className="flex flex-col flex-1 overflow-hidden">
          <div className="p-6 space-y-5 overflow-y-auto flex-1">
            {modalError && (
              <div
                role="alert"
                className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-start space-x-2"
              >
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-400" />
                <span>{modalError}</span>
              </div>
            )}

            {strippedSecrets.length > 0 && (
              <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs flex items-start space-x-2">
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
                <span>
                  Masked secret field(s) ({strippedSecrets.join(', ')}) were cleared from the run
                  snapshot—re-enter them below or use a Credential Store target.
                </span>
              </div>
            )}

            {/* Schedule Name & Workflow */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                  Schedule Name
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Daily — my_workflow"
                  value={schedName}
                  onChange={(e) => {
                    setSchedName(e.target.value);
                    setNameEditedManually(true);
                  }}
                  className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:border-sky-500"
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="block text-xs font-semibold uppercase text-slate-400">
                    Target Workflow
                  </label>
                  {hasCustomWorkflows && (
                    <label className="inline-flex items-center space-x-1.5 text-[11px] text-slate-400 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={showTemplates}
                        onChange={(e) => setShowTemplates(e.target.checked)}
                        className="rounded border-slate-700 bg-slate-950 text-sky-500 focus:ring-0"
                      />
                      <span>Include templates</span>
                    </label>
                  )}
                </div>
                <select
                  value={schedWorkflow}
                  onChange={(e) => handleWorkflowChange(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none focus:border-sky-500"
                >
                  {visibleWorkflows.map((wf) => (
                    <option key={wf.id} value={wf.id}>
                      {wf.name} ({wf.id}){wf.is_default ? ' — Template' : ''}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Human-first Cadence Picker */}
            <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="text-xs font-semibold uppercase text-slate-300">
                  Schedule Cadence
                </label>
                <div className="inline-flex rounded-lg bg-slate-900 p-0.5 border border-slate-800 text-xs">
                  {(
                    [
                      { id: 'daily', label: 'Daily' },
                      { id: 'interval', label: 'Interval' },
                      { id: 'weekly', label: 'Weekly' },
                      { id: 'custom', label: 'Custom Cron' },
                    ] as const
                  ).map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => handleCadenceModeChange(tab.id)}
                      className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                        cadenceMode === tab.id
                          ? 'bg-sky-600 text-white'
                          : 'text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
              </div>

              {cadenceMode === 'daily' && (
                <div className="flex flex-wrap items-center gap-3">
                  <span className="text-xs text-slate-400">Run every day at (local time):</span>
                  <input
                    type="time"
                    value={timeHHMM}
                    onChange={(e) => setTimeHHMM(e.target.value)}
                    className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-sm font-mono text-amber-300 focus:outline-none focus:border-sky-500"
                  />
                </div>
              )}

              {cadenceMode === 'interval' && (
                <div className="flex flex-wrap gap-1.5">
                  {INTERVAL_PRESETS.map((p) => (
                    <button
                      key={p.cron}
                      type="button"
                      onClick={() => setIntervalCron(p.cron)}
                      className={`px-2.5 py-1 rounded-lg text-xs border transition-colors ${
                        intervalCron === p.cron
                          ? 'bg-sky-500/20 text-sky-300 border-sky-500/40 font-semibold'
                          : 'bg-slate-900 text-slate-400 border-slate-800 hover:border-slate-700'
                      }`}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>
              )}

              {cadenceMode === 'weekly' && (
                <div className="space-y-2.5">
                  <div className="flex flex-wrap gap-1.5">
                    {WEEKDAY_OPTIONS.map((d) => {
                      const active = weekdays.includes(d.value);
                      return (
                        <button
                          key={d.value}
                          type="button"
                          onClick={() => toggleWeekday(d.value)}
                          className={`px-2.5 py-1 rounded-lg text-xs border transition-colors ${
                            active
                              ? 'bg-sky-500/20 text-sky-300 border-sky-500/40 font-semibold'
                              : 'bg-slate-900 text-slate-400 border-slate-800 hover:border-slate-700'
                          }`}
                        >
                          {d.label}
                        </button>
                      );
                    })}
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-xs text-slate-400">At (local time):</span>
                    <input
                      type="time"
                      value={timeHHMM}
                      onChange={(e) => setTimeHHMM(e.target.value)}
                      className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-sm font-mono text-amber-300 focus:outline-none focus:border-sky-500"
                    />
                  </div>
                </div>
              )}

              {cadenceMode === 'custom' && (
                <input
                  type="text"
                  value={customCron}
                  onChange={(e) => setCustomCron(e.target.value)}
                  placeholder="0 9 * * *"
                  className="w-full bg-slate-900 border border-slate-700 font-mono rounded-lg px-3 py-2 text-sm text-amber-300 focus:outline-none focus:border-sky-500"
                />
              )}

              {/* Live UTC Cron + Next Run Preview */}
              <div className="pt-2 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center space-x-2">
                  {cronValidation?.valid === false ? (
                    <span className="text-rose-400 inline-flex items-center space-x-1">
                      <AlertCircle className="h-3.5 w-3.5" />
                      <span>{cronValidation.error || 'Invalid cron expression'}</span>
                    </span>
                  ) : (
                    <span className="text-emerald-400 inline-flex items-center space-x-1">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      <span>
                        {cronValidation?.human_description || 'Valid schedule'}
                        {cronValidation?.next_runs?.[0] && (
                          <span className="text-slate-400 ml-2">
                            (Next: {new Date(cronValidation.next_runs[0]).toLocaleString()})
                          </span>
                        )}
                      </span>
                    </span>
                  )}
                </div>
                <span className="font-mono text-[11px] text-slate-400 bg-slate-900 px-2 py-0.5 rounded border border-slate-800">
                  UTC: {effectiveCron}
                </span>
              </div>
            </div>

            {/* Workflow Inputs: Dynamic Form or Raw JSON */}
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold uppercase text-slate-300">
                  Workflow Inputs ({selectedWorkflow?.inputs?.length || 0})
                </label>
                <button
                  type="button"
                  onClick={handleToggleJsonMode}
                  className="inline-flex items-center space-x-1.5 text-xs text-sky-400 hover:text-sky-300 transition-colors"
                >
                  {rawJsonMode ? (
                    <>
                      <Sliders className="h-3.5 w-3.5" />
                      <span>Form View</span>
                    </>
                  ) : (
                    <>
                      <Code2 className="h-3.5 w-3.5" />
                      <span>Edit as JSON</span>
                    </>
                  )}
                </button>
              </div>

              {rawJsonMode ? (
                <textarea
                  rows={7}
                  value={rawJsonText}
                  onChange={(e) => setRawJsonText(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 font-mono rounded-xl px-3 py-2.5 text-xs text-slate-200 focus:outline-none focus:border-sky-500"
                  placeholder="{}"
                />
              ) : selectedWorkflow?.inputs && selectedWorkflow.inputs.length > 0 ? (
                <div className="p-4 rounded-xl bg-slate-950/50 border border-slate-800">
                  <DynamicInputForm
                    key={`${schedWorkflow}:${isOpen}`}
                    workflowId={schedWorkflow}
                    fields={selectedWorkflow.inputs}
                    profiles={selectedWorkflow.profiles}
                    activeEnvironment={activeEnvironment}
                    initialValues={formValues}
                    onValuesChange={setFormValues}
                    onSubmit={() => {}}
                    hideSubmit
                  />
                </div>
              ) : (
                <div className="p-3 rounded-xl bg-slate-950/40 border border-slate-800 text-xs text-slate-400">
                  This workflow has no declared input parameters.
                </div>
              )}
            </div>
          </div>

          {/* Footer */}
          <div className="flex items-center justify-end space-x-3 px-6 py-4 border-t border-slate-800 bg-slate-900/95 shrink-0">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="px-4 py-2 text-xs font-medium text-slate-400 hover:text-slate-200"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || cronValidation?.valid === false || !schedWorkflow}
              className="px-4 py-2 text-xs font-semibold text-white bg-sky-600 hover:bg-sky-500 rounded-lg shadow-sm disabled:opacity-50 transition-all"
            >
              {submitting
                ? isEditing
                  ? 'Saving Changes...'
                  : 'Creating Schedule...'
                : isEditing
                ? 'Save Changes'
                : 'Create Schedule'}
            </button>
          </div>
        </form>
      </div>
    </AccessibleModal>
  );
};
