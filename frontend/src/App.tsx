import React, { useState, useEffect, useCallback } from 'react';
import { Navbar } from './shared/components/Navbar';
import { WorkflowsPage } from './features/workflows/WorkflowsPage';
import { LiveRunPage } from './features/runs/LiveRunPage';
import { AutomationPage } from './features/automation/AutomationPage';
import { ScheduleModal } from './features/automation/ScheduleModal';
import { RunHistoryTable } from './features/runs/RunHistoryTable';
import { RunDetailModal } from './features/runs/RunDetailModal';
import { RunComparatorModal } from './features/runs/RunComparatorModal';
import { AuthModal } from './features/settings/AuthModal';
import { CredentialsModal } from './features/settings/CredentialsModal';
import { ConfigModal } from './features/settings/ConfigModal';
import {
  getWorkflows,
  getRuns,
  triggerRun,
  deleteRun,
  getMe,
  resumeRun,
  cleanupRuns,
  clearAllRuns,
  getEnvironments,
  setActiveApiEnvironment,
  getActiveApiEnvironment,
} from './api';
import { ErrorBoundary } from './shared/components/ErrorBoundary';
import { WorkflowSchema, WorkflowRun, UserProfile, EnvironmentInfo } from './types';
import { RotateCw, AlertTriangle, PlayCircle } from 'lucide-react';

export function App() {
  const urlParams = new URLSearchParams(window.location.search);
  const initialTab = (urlParams.get('tab') as 'workflows' | 'live' | 'history' | 'automation') || 'workflows';
  const initialRunId = urlParams.get('run_id');
  const initialEnvParam = urlParams.get('env');
  const initialCompareA = urlParams.get('compare_a');
  const initialCompareB = urlParams.get('compare_b');
  const initialEnvA = urlParams.get('env_a') || initialEnvParam || undefined;
  const initialEnvB = urlParams.get('env_b') || initialEnvParam || undefined;

  const [currentTab, setCurrentTab] = useState<'workflows' | 'live' | 'history' | 'automation'>(initialTab);
  const [workflows, setWorkflows] = useState<Record<string, WorkflowSchema>>({});
  const [recentRuns, setRecentRuns] = useState<WorkflowRun[]>([]);
  const [activeRunId, setActiveRunId] = useState<string | null>(initialRunId);
  const [selectedRunModal, setSelectedRunModal] = useState<WorkflowRun | null>(null);
  const [comparatorTarget, setComparatorTarget] = useState<{
    runA: string;
    runB: string;
    envA?: string;
    envB?: string;
  } | null>(
    initialCompareA && initialCompareB
      ? { runA: initialCompareA, runB: initialCompareB, envA: initialEnvA, envB: initialEnvB }
      : null
  );
  const [isLoadingWorkflows, setIsLoadingWorkflows] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Environments State
  const [environments, setEnvironments] = useState<EnvironmentInfo[]>([
    {
      id: 'dev',
      label: 'Development',
      badge: 'DEV',
      color: 'emerald',
      description: 'Local sandbox and feature testing',
      is_prod: false,
      requires_confirmation: false,
    },
    {
      id: 'uat',
      label: 'UAT / Staging',
      badge: 'UAT',
      color: 'amber',
      description: 'Integration and pre-release verification',
      is_prod: false,
      requires_confirmation: false,
    },
    {
      id: 'prod',
      label: 'Production',
      badge: 'PROD',
      color: 'rose',
      description: 'Live customer workloads with guardrails',
      is_prod: true,
      requires_confirmation: true,
    },
  ]);
  const [activeEnvironment, setActiveEnvironment] = useState<string>(initialEnvParam || getActiveApiEnvironment());

  // Authentication State
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [isCredentialsModalOpen, setIsCredentialsModalOpen] = useState(false);
  const [isConfigModalOpen, setIsConfigModalOpen] = useState(false);
  const [scheduleDraft, setScheduleDraft] = useState<{
    isOpen: boolean;
    workflowName?: string;
    inputs?: Record<string, any>;
  }>({ isOpen: false });

  const handleTabChange = (tab: 'workflows' | 'live' | 'history' | 'automation') => {
    setCurrentTab(tab);
    const params = new URLSearchParams(window.location.search);
    params.set('tab', tab);
    if (tab !== 'live') params.delete('run_id');
    window.history.replaceState({}, '', `${window.location.pathname}?${params.toString()}`);
    if (tab === 'history' || tab === 'workflows') {
      getRuns(50, undefined, undefined, activeEnvironment)
        .then(setRecentRuns)
        .catch(() => {});
    }
  };

  const activeEnvRef = React.useRef(activeEnvironment);
  useEffect(() => {
    activeEnvRef.current = activeEnvironment;
  }, [activeEnvironment]);

  const handleSelectEnvironment = async (envId: string) => {
    setActiveApiEnvironment(envId);
    setActiveEnvironment(envId);
    activeEnvRef.current = envId;
    try {
      const runsData = await getRuns(50, undefined, undefined, envId);
      if (activeEnvRef.current === envId) {
        setRecentRuns(runsData);
      }
    } catch (e) {
      console.error('Failed to load runs for environment:', envId, e);
    }
  };

  // Initial load (runs once on mount)
  const loadInitialData = useCallback(async (isCancelled?: () => boolean) => {
    try {
      const [envData, wfData, runsData, userProfile] = await Promise.all([
        getEnvironments().catch(() => null),
        getWorkflows(),
        getRuns(50, undefined, undefined, activeEnvRef.current),
        getMe().catch(() => ({
          authenticated: false,
          username: 'anonymous',
          role: 'guest',
          auth_enabled: true,
        })),
      ]);
      if (isCancelled?.()) return;
      if (envData && envData.allowed_environments?.length > 0) {
        setEnvironments(envData.allowed_environments);
        if (envData.active_env) {
          const resolvedEnv = initialEnvParam || activeEnvRef.current || envData.active_env;
          setActiveEnvironment(resolvedEnv);
          setActiveApiEnvironment(resolvedEnv);
          activeEnvRef.current = resolvedEnv;
        }
      }
      setWorkflows(wfData);
      setRecentRuns(runsData);
      setCurrentUser(userProfile);
      setLoadError(null);
    } catch (err: any) {
      if (isCancelled?.()) return;
      console.error('Failed to load initial platform data:', err);
      setLoadError(err?.message || 'Unable to connect to Valiant Engine');
    } finally {
      if (!isCancelled?.()) {
        setIsLoadingWorkflows(false);
      }
    }
  }, [initialEnvParam]);

  useEffect(() => {
    let cancelled = false;
    void loadInitialData(() => cancelled);
    return () => {
      cancelled = true;
    };
  }, [loadInitialData]);

  useEffect(() => {
    let cancelled = false;
    const interval = setInterval(async () => {
      try {
        const runsData = await getRuns(50, undefined, undefined, activeEnvironment);
        if (!cancelled && activeEnvRef.current === activeEnvironment) {
          setRecentRuns(runsData);
        }
      } catch {
        // quiet poll fail
      }
    }, 5000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [activeEnvironment]);

  const handleTriggerRun = async (
    workflowName: string,
    inputs: Record<string, any>,
    meta?: { environment?: string; profile?: string }
  ) => {
    const targetEnv = meta?.environment || activeEnvironment;
    const targetProfile = meta?.profile || targetEnv;
    try {
      const res = await triggerRun(workflowName, inputs, true, targetEnv, targetProfile);
      setActiveRunId(res.run_id);
      handleTabChange('live');
      const params = new URLSearchParams(window.location.search);
      params.set('tab', 'live');
      params.set('run_id', res.run_id);
      window.history.replaceState({}, '', `${window.location.pathname}?${params.toString()}`);
      // Refresh runs list for target environment
      getRuns(50, undefined, undefined, targetEnv).then(setRecentRuns).catch((e) => console.error('Failed to refresh runs:', e));
    } catch (err: any) {
      alert(`Error triggering workflow: ${err.message}`);
    }
  };

  const handleResumeRun = async (runId: string, fromStep?: string) => {
    try {
      const result = await resumeRun(runId, fromStep, undefined, activeEnvironment);
      setActiveRunId(result.run_id);
      setCurrentTab('live');
      const params = new URLSearchParams(window.location.search);
      params.set('tab', 'live');
      params.set('run_id', result.run_id);
      window.history.replaceState({}, '', `${window.location.pathname}?${params.toString()}`);
      getRuns(50, undefined, undefined, activeEnvironment).then(setRecentRuns).catch((e) => console.error('Failed to refresh runs:', e));
    } catch (err: any) {
      alert(`Failed to resume workflow run: ${err.message}`);
    }
  };

  const handlePruneRuns = async (keepCount: number) => {
    try {
      const res = await cleanupRuns(keepCount, activeEnvironment);
      alert(res.message);
      const updated = await getRuns(50, undefined, undefined, activeEnvironment);
      setRecentRuns(updated);
    } catch (err: any) {
      alert(`Failed to prune runs: ${err.message}`);
    }
  };

  const handleClearAllRuns = async () => {
    if (!confirm(`Clear all runs and run vacuum in ${activeEnvironment.toUpperCase()} database?`)) return;
    try {
      await clearAllRuns(activeEnvironment);
      setRecentRuns([]);
      if (activeRunId) {
        setActiveRunId(null);
        handleTabChange('workflows');
      }
    } catch (err: any) {
      alert(`Failed to clear run history: ${err.message}`);
    }
  };

  const handleRerun = (workflowName: string, inputs: Record<string, any>) => {
    handleTriggerRun(workflowName, inputs, { environment: activeEnvironment });
  };

  const handleDeleteRun = async (runId: string) => {
    if (!confirm(`Delete execution record ${runId}?`)) return;
    try {
      await deleteRun(runId, activeEnvironment);
      setRecentRuns((prev) => prev.filter((r) => r.id !== runId));
      if (activeRunId === runId) {
        setActiveRunId(null);
        handleTabChange('workflows');
      }
    } catch (e: any) {
      alert(e.message);
    }
  };

  const handleOpenComparator = (runAId: string, runBId?: string, envA?: string, envB?: string) => {
    let resolvedB = runBId;
    let resolvedEnvB = envB;
    if (!resolvedB) {
      const other = recentRuns.find((r) => r.id !== runAId);
      if (other) {
        resolvedB = other.id;
        resolvedEnvB = other.environment || activeEnvironment;
      } else {
        resolvedB = runAId;
        resolvedEnvB = envA || activeEnvironment;
      }
    }
    setComparatorTarget({
      runA: runAId,
      runB: resolvedB,
      envA: envA || activeEnvironment,
      envB: resolvedEnvB || activeEnvironment,
    });
  };

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col font-sans">
      <Navbar
        currentTab={currentTab}
        onSelectTab={handleTabChange}
        activeRunId={activeRunId}
        currentUser={currentUser}
        onOpenAuth={() => setIsAuthModalOpen(true)}
        onOpenCredentials={() => setIsCredentialsModalOpen(true)}
        onOpenConfig={() => setIsConfigModalOpen(true)}
        environments={environments}
        activeEnvironment={activeEnvironment}
        onSelectEnvironment={handleSelectEnvironment}
      />

      <main className="flex-1 w-full max-w-[1920px] 2xl:max-w-none 2xl:px-12 mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {isLoadingWorkflows ? (
          <div className="py-24 flex flex-col items-center justify-center space-y-3 text-slate-400">
            <RotateCw className="h-8 w-8 animate-spin text-sky-500" />
            <p className="text-sm font-medium">Connecting to Valiant Engine...</p>
          </div>
        ) : loadError ? (
          <div
            role="alert"
            className="py-16 px-6 max-w-lg mx-auto my-8 rounded-2xl bg-slate-900/70 border border-rose-500/30 flex flex-col items-center text-center space-y-4"
          >
            <AlertTriangle className="h-8 w-8 text-rose-400" />
            <div className="space-y-1">
              <h2 className="text-base font-bold text-slate-100">Failed to Load Platform Data</h2>
              <p className="text-xs text-slate-400 font-mono">{loadError}</p>
            </div>
            <button
              type="button"
              onClick={() => {
                setIsLoadingWorkflows(true);
                loadInitialData();
              }}
              className="inline-flex items-center space-x-1.5 px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold transition-colors"
            >
              <RotateCw className="h-3.5 w-3.5" />
              <span>Retry Connection</span>
            </button>
          </div>
        ) : (
          <ErrorBoundary>
            {currentTab === 'workflows' && (
              <WorkflowsPage
                workflows={workflows}
                recentRuns={recentRuns}
                onTriggerRun={handleTriggerRun}
                onScheduleWorkflow={(workflowName, inputs) =>
                  setScheduleDraft({ isOpen: true, workflowName, inputs })
                }
                activeEnvironment={activeEnvironment}
              />
            )}

            {currentTab === 'live' && activeRunId && (
              <LiveRunPage
                key={activeRunId}
                runId={activeRunId}
                onBackToWorkflows={() => handleTabChange('workflows')}
                onScheduleRun={(workflowName, inputs) =>
                  setScheduleDraft({ isOpen: true, workflowName, inputs })
                }
                onSelectRunId={(nextRunId) => {
                  setActiveRunId(nextRunId);
                  const params = new URLSearchParams(window.location.search);
                  params.set('tab', 'live');
                  params.set('run_id', nextRunId);
                  window.history.replaceState({}, '', `${window.location.pathname}?${params.toString()}`);
                }}
              />
            )}

            {currentTab === 'live' && !activeRunId && (
              <div className="py-20 px-6 max-w-lg mx-auto my-8 rounded-2xl bg-slate-900/50 border border-slate-800 flex flex-col items-center text-center space-y-4">
                <PlayCircle className="h-9 w-9 text-slate-500" />
                <div className="space-y-1">
                  <h2 className="text-base font-bold text-slate-100">No Active Run Selected</h2>
                  <p className="text-xs text-slate-400">
                    Launch a workflow from the catalog or select an execution from Run History to view live telemetry.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => handleTabChange('workflows')}
                  className="px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold transition-colors"
                >
                  Browse Workflows
                </button>
              </div>
            )}

            {currentTab === 'history' && (
              <div className="space-y-6">
                <div>
                  <h2 className="text-xl font-bold text-slate-100">
                    Execution History ({activeEnvironment.toUpperCase()})
                  </h2>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Persistent audit trail for isolated database{' '}
                    <span className="font-mono text-slate-300 font-semibold">
                      valiant_{activeEnvironment}.db
                    </span>
                    .
                  </p>
                </div>
                <RunHistoryTable
                  runs={recentRuns}
                  activeEnvironment={activeEnvironment}
                  onSelectRun={setSelectedRunModal}
                  onRerun={handleRerun}
                  onScheduleRun={(run) =>
                    setScheduleDraft({
                      isOpen: true,
                      workflowName: run.workflow_name,
                      inputs: run.inputs || {},
                    })
                  }
                  onResume={handleResumeRun}
                  onDeleteRun={handleDeleteRun}
                  onPruneRuns={handlePruneRuns}
                  onClearAllRuns={handleClearAllRuns}
                  onCompareRuns={handleOpenComparator}
                />
              </div>
            )}

            {currentTab === 'automation' && (
              <AutomationPage
                workflows={workflows}
                activeEnvironment={activeEnvironment}
                onViewRunDetail={(runId) => handleOpenComparator(runId)}
                onRunTriggered={(runId) => {
                  setActiveRunId(runId);
                  setCurrentTab('live');
                  const params = new URLSearchParams(window.location.search);
                  params.set('tab', 'live');
                  params.set('run_id', runId);
                  window.history.replaceState({}, '', `${window.location.pathname}?${params.toString()}`);
                  getRuns(50, undefined, undefined, activeEnvironment)
                    .then(setRecentRuns)
                    .catch(() => {});
                }}
              />
            )}
          </ErrorBoundary>
        )}
      </main>

      {/* Modal for Inspecting Any Historical Run */}
      <RunDetailModal
        key={selectedRunModal?.id ?? 'none'}
        run={selectedRunModal}
        onClose={() => setSelectedRunModal(null)}
        onResumeRun={handleResumeRun}
        onOpenComparator={(runId, env) => handleOpenComparator(runId, undefined, env)}
        onScheduleRun={(run) =>
          setScheduleDraft({
            isOpen: true,
            workflowName: run.workflow_name,
            inputs: run.inputs || {},
          })
        }
      />

      {/* Modal for Side-by-Side Regression and Latency Diffing */}
      {comparatorTarget && (
        <RunComparatorModal
          runAId={comparatorTarget.runA}
          runBId={comparatorTarget.runB}
          envA={comparatorTarget.envA}
          envB={comparatorTarget.envB}
          availableRuns={recentRuns}
          onClose={() => {
            setComparatorTarget(null);
            const params = new URLSearchParams(window.location.search);
            params.delete('compare_a');
            params.delete('compare_b');
            window.history.replaceState({}, '', `${window.location.pathname}?${params.toString()}`);
          }}
          onSelectRunDetail={(run) => {
            setComparatorTarget(null);
            setSelectedRunModal(run);
          }}
        />
      )}

      {/* Operator Authentication Modal */}
      <AuthModal
        isOpen={isAuthModalOpen}
        onClose={() => setIsAuthModalOpen(false)}
        currentUser={currentUser}
        onAuthChange={(user) => {
          setCurrentUser(user);
          getRuns(50, undefined, undefined, activeEnvironment).then(setRecentRuns).catch((e) => console.error('Failed to refresh runs:', e));
        }}
      />

      {/* OS Credential Store Modal */}
      <CredentialsModal
        isOpen={isCredentialsModalOpen}
        onClose={() => setIsCredentialsModalOpen(false)}
      />

      {/* Shared Workflow Config Modal */}
      <ConfigModal
        isOpen={isConfigModalOpen}
        onClose={() => setIsConfigModalOpen(false)}
        activeEnvironment={activeEnvironment}
      />

      {/* Quick Schedule Modal (launched from Run History, Run Details, Live Run, or Workflows) */}
      <ScheduleModal
        isOpen={scheduleDraft.isOpen}
        onClose={() => setScheduleDraft({ isOpen: false })}
        workflows={workflows}
        activeEnvironment={activeEnvironment}
        initialWorkflowName={scheduleDraft.workflowName}
        initialInputs={scheduleDraft.inputs}
        onCreated={() => {
          handleTabChange('automation');
        }}
      />
    </div>
  );
}

export default App;
