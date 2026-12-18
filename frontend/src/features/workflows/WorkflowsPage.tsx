import React, { useState, useMemo } from 'react';
import { WorkflowSchema, WorkflowRun } from '../../types';
import { DynamicInputForm } from './DynamicInputForm';
import { WorkflowDAG } from './WorkflowDAG';
import { AccessibleModal } from '../../shared/components/AccessibleModal';
import {
  CatalogViewMode,
  buildLastRunMap,
  formatRelativeTime,
  sortWorkflowsWithPins,
} from './workflowCatalogUtils';
import {
  Layers,
  Play,
  Tag,
  X,
  Search,
  TrendingUp,
  Activity,
  Network,
  SlidersHorizontal,
  Eye,
  EyeOff,
  LayoutGrid,
  List,
  Star,
  CheckCircle2,
  XCircle,
  Clock,
  CalendarClock,
} from 'lucide-react';

interface WorkflowsPageProps {
  workflows: Record<string, WorkflowSchema>;
  recentRuns: WorkflowRun[];
  onTriggerRun: (workflowName: string, inputs: Record<string, any>, meta?: { environment?: string; profile?: string }) => void;
  onScheduleWorkflow?: (workflowName: string, inputs: Record<string, any>) => void;
  activeEnvironment?: string;
  isLoading?: boolean;
}

export const WorkflowsPage: React.FC<WorkflowsPageProps> = ({
  workflows,
  recentRuns,
  onTriggerRun,
  onScheduleWorkflow,
  activeEnvironment = 'dev',
  isLoading = false,
}) => {
  const urlParams = new URLSearchParams(window.location.search);
  const initialModalWf = urlParams.get('modal_wf');

  const [selectedWorkflow, setSelectedWorkflow] = useState<WorkflowSchema | null>(() =>
    initialModalWf && workflows[initialModalWf] ? workflows[initialModalWf] : null
  );
  const [modalTab, setModalTab] = useState<'inputs' | 'dag'>('inputs');
  const [search, setSearch] = useState('');
  const [selectedTag, setSelectedTag] = useState<string | null>(null);

  const [showDefaultsOverride, setShowDefaultsOverride] = useState<boolean | null>(() => {
    try {
      const saved = localStorage.getItem('valiant_show_defaults');
      return saved !== null ? saved === 'true' : null;
    } catch {
      return null;
    }
  });
  const hasCustomWorkflows = Object.values(workflows).some((w) => !w.is_default);
  const showDefaults = showDefaultsOverride ?? !hasCustomWorkflows;
  const setShowDefaults = (val: boolean) => setShowDefaultsOverride(val);
  const [isTagsExpanded, setIsTagsExpanded] = useState(false);

  const [viewModeOverride, setViewModeOverride] = useState<CatalogViewMode | null>(() => {
    try {
      const saved = localStorage.getItem('valiant_wf_view_mode');
      return saved === 'grid' || saved === 'list' ? saved : null;
    } catch {
      return null;
    }
  });

  const [pinnedIds, setPinnedIds] = useState<string[]>(() => {
    try {
      const raw = localStorage.getItem('valiant_pinned_workflows');
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  });

  const togglePin = (wfId: string) => {
    setPinnedIds((prev) => {
      const next = prev.includes(wfId) ? prev.filter((id) => id !== wfId) : [...prev, wfId];
      try {
        localStorage.setItem('valiant_pinned_workflows', JSON.stringify(next));
      } catch {
        // ignore storage quota errors
      }
      return next;
    });
  };

  const lastRunMap = useMemo(() => buildLastRunMap(recentRuns), [recentRuns]);

  const workflowList = Object.values(workflows);
  const defaultCount = workflowList.filter((w) => w.is_default).length;

  // Compute summary stats
  const totalRuns = recentRuns.length;
  const successfulRuns = recentRuns.filter((r) => r.status === 'completed' && r.success).length;
  const successRate = totalRuns > 0 ? Math.round((successfulRuns / totalRuns) * 100) : 100;

  // Base workflows list taking template visibility into account
  const visibleWorkflows = workflowList.filter((wf) => showDefaults || !wf.is_default);

  // Filter workflows by search and selected tag, then place pinned workflows first
  const filteredWorkflows = useMemo(() => {
    const matching = visibleWorkflows.filter((wf) => {
      const q = search.toLowerCase();
      const matchesSearch =
        (wf.name || '').toLowerCase().includes(q) ||
        (wf.description || '').toLowerCase().includes(q) ||
        (wf.id || '').toLowerCase().includes(q);
      const matchesTag = !selectedTag || wf.tags?.includes(selectedTag);
      return matchesSearch && matchesTag;
    });
    return sortWorkflowsWithPins(matching, pinnedIds);
  }, [visibleWorkflows, search, selectedTag, pinnedIds]);

  const viewMode: CatalogViewMode = viewModeOverride ?? (visibleWorkflows.length > 9 ? 'list' : 'grid');
  const handleSelectViewMode = (mode: CatalogViewMode) => {
    setViewModeOverride(mode);
    try {
      localStorage.setItem('valiant_wf_view_mode', mode);
    } catch {
      // ignore storage quota errors
    }
  };

  // Only derive tags from active visible workflows (hidden templates hide their tags too!)
  const allTags = Array.from(new Set(visibleWorkflows.flatMap((w) => w.tags || []))).sort();

  return (
    <div className="space-y-8 animate-fadeIn">
      {/* Metrics Banner */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-5 rounded-2xl bg-gradient-to-b from-slate-900 to-slate-900/60 border border-slate-800 flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-slate-400 uppercase tracking-wider">
              Available Workflows
            </p>
            <p className="text-3xl font-bold text-white mt-1">{visibleWorkflows.length}</p>
          </div>
          <div className="h-12 w-12 rounded-xl bg-sky-500/10 border border-sky-500/20 flex items-center justify-center text-sky-400">
            <Layers className="h-6 w-6" />
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-gradient-to-b from-slate-900 to-slate-900/60 border border-slate-800 flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-slate-400 uppercase tracking-wider">
              Recorded Runs
            </p>
            <p className="text-3xl font-bold text-white mt-1">{totalRuns}</p>
          </div>
          <div className="h-12 w-12 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
            <Activity className="h-6 w-6" />
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-gradient-to-b from-slate-900 to-slate-900/60 border border-slate-800 flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-slate-400 uppercase tracking-wider">
              Success Rate
            </p>
            <p className="text-3xl font-bold text-white mt-1">
              <span className="text-emerald-400">{successRate}%</span>
            </p>
          </div>
          <div className="h-12 w-12 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400">
            <TrendingUp className="h-6 w-6" />
          </div>
        </div>
      </div>

      {/* Catalog Search & Filter Header */}
      <div className="flex flex-col lg:flex-row gap-4 items-start lg:items-center justify-between">
        <div className="relative w-full lg:w-96 shrink-0">
          <Search className="absolute left-3.5 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            aria-label="Search workflows by name or keyword"
            placeholder="Search workflows by name or keyword..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-10 pr-4 py-2 text-sm bg-slate-900 border border-slate-800 rounded-xl text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-sky-500 transition-colors"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2.5 w-full lg:w-auto lg:justify-end">
          {defaultCount > 0 && (
            <button
              type="button"
              onClick={() => {
                const next = !showDefaults;
                setShowDefaults(next);
                try {
                  localStorage.setItem('valiant_show_defaults', String(next));
                } catch {
                  // ignore storage errors
                }
                // If currently active tag belongs only to templates, clear it
                if (selectedTag && !workflowList.some((w) => (!next ? !w.is_default : true) && w.tags?.includes(selectedTag))) {
                  setSelectedTag(null);
                }
              }}
              className={`inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-xl text-xs font-medium border transition-colors ${
                showDefaults
                  ? 'bg-slate-900 border-slate-700/80 text-slate-300 hover:text-white hover:border-slate-600'
                  : 'bg-indigo-500/10 border-indigo-500/30 text-indigo-400 hover:bg-indigo-500/20'
              }`}
              title={showDefaults ? 'Hide built-in templates from catalog' : 'Show built-in templates in catalog'}
            >
              {showDefaults ? (
                <EyeOff className="h-3.5 w-3.5 text-slate-400" />
              ) : (
                <Eye className="h-3.5 w-3.5 text-indigo-400" />
              )}
              <span>{showDefaults ? 'Templates' : 'Templates Hidden'}</span>
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-800/80 border border-slate-700 font-mono text-slate-300">
                {defaultCount}
              </span>
            </button>
          )}

          {/* Grid / List View Switcher */}
          <div className="inline-flex items-center rounded-xl bg-slate-900 border border-slate-800 p-0.5 shrink-0">
            <button
              type="button"
              onClick={() => handleSelectViewMode('grid')}
              aria-label="Grid view"
              title="Compact Grid View"
              className={`inline-flex items-center space-x-1 px-2.5 py-1 rounded-lg text-xs font-medium transition-colors ${
                viewMode === 'grid'
                  ? 'bg-sky-600 text-white shadow-sm'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <LayoutGrid className="h-3.5 w-3.5" />
              <span>Grid</span>
            </button>
            <button
              type="button"
              onClick={() => handleSelectViewMode('list')}
              aria-label="List view"
              title="Compact Table List View"
              className={`inline-flex items-center space-x-1 px-2.5 py-1 rounded-lg text-xs font-medium transition-colors ${
                viewMode === 'list'
                  ? 'bg-sky-600 text-white shadow-sm'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <List className="h-3.5 w-3.5" />
              <span>List</span>
            </button>
          </div>

          {allTags.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                onClick={() => setSelectedTag(null)}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium transition-colors ${
                  selectedTag === null
                    ? 'bg-sky-500/20 text-sky-400 border border-sky-500/30'
                    : 'bg-slate-900 text-slate-400 border border-slate-800 hover:text-slate-200'
                }`}
              >
                All
              </button>
              {(isTagsExpanded ? allTags : allTags.slice(0, 6)).map((tag) => (
                <button
                  key={tag}
                  onClick={() => setSelectedTag(selectedTag === tag ? null : tag)}
                  className={`px-2.5 py-1 rounded-lg text-xs font-medium transition-colors ${
                    selectedTag === tag
                      ? 'bg-sky-500/20 text-sky-400 border border-sky-500/30'
                      : 'bg-slate-900 text-slate-400 border border-slate-800 hover:text-slate-200'
                  }`}
                >
                  #{tag}
                </button>
              ))}
              {allTags.length > 6 && (
                <button
                  type="button"
                  onClick={() => setIsTagsExpanded((prev) => !prev)}
                  className="px-2 py-1 rounded-lg text-xs font-medium bg-slate-900/80 border border-slate-800 text-slate-400 hover:text-slate-200 transition-colors"
                  title={isTagsExpanded ? 'Show fewer tags' : `Show all ${allTags.length} tags`}
                >
                  {isTagsExpanded ? 'Show Less' : `+${allTags.length - 6} more`}
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Workflow Catalog: Compact List View or Compact Grid View */}
      {viewMode === 'list' ? (
        <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/50">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-900/80 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                <th className="py-3 pl-4 pr-2 w-8">
                  <span className="sr-only">Pin</span>
                </th>
                <th className="py-3 px-3">Workflow</th>
                <th className="py-3 px-3 whitespace-nowrap">Last Run</th>
                <th className="py-3 px-3 whitespace-nowrap">Steps</th>
                <th className="py-3 px-3">Tags</th>
                <th className="py-3 px-4 text-right whitespace-nowrap">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {filteredWorkflows.map((wf) => {
                const isPinned = pinnedIds.includes(wf.id);
                const lastRun = lastRunMap[wf.id];
                return (
                  <tr
                    key={wf.id}
                    className={`hover:bg-slate-800/35 transition-colors ${
                      isPinned ? 'bg-amber-500/[0.03]' : ''
                    }`}
                  >
                    <td className="py-2.5 pl-4 pr-2">
                      <button
                        type="button"
                        onClick={() => togglePin(wf.id)}
                        aria-label={isPinned ? `Unpin ${wf.name}` : `Pin ${wf.name}`}
                        title={isPinned ? 'Unpin workflow' : 'Pin workflow to top'}
                        className={`p-1 rounded-md transition-colors ${
                          isPinned
                            ? 'text-amber-400 hover:text-amber-300'
                            : 'text-slate-600 hover:text-amber-400'
                        }`}
                      >
                        <Star className={`h-3.5 w-3.5 ${isPinned ? 'fill-amber-400' : ''}`} />
                      </button>
                    </td>
                    <td className="py-2.5 px-3 max-w-md">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-100 text-sm truncate">
                          {wf.name}
                        </span>
                        <span className="font-mono text-[10px] text-slate-500 shrink-0">
                          {wf.id}
                        </span>
                        {wf.is_default && (
                          <span className="px-1.5 py-0.5 rounded text-[9px] font-mono text-amber-300 bg-amber-500/10 border border-amber-500/20 shrink-0">
                            Template
                          </span>
                        )}
                      </div>
                      {wf.description && (
                        <p className="text-[11px] text-slate-400 truncate mt-0.5" title={wf.description}>
                          {wf.description}
                        </p>
                      )}
                    </td>
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      {lastRun ? (
                        <span
                          className={`inline-flex items-center space-x-1 px-2 py-0.5 rounded-full text-[11px] font-medium border ${
                            lastRun.status === 'completed' && lastRun.success
                              ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                              : lastRun.status === 'failed' || !lastRun.success
                              ? 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                              : 'bg-sky-500/10 text-sky-400 border-sky-500/20'
                          }`}
                        >
                          {lastRun.status === 'completed' && lastRun.success ? (
                            <CheckCircle2 className="h-3 w-3" />
                          ) : lastRun.status === 'failed' || !lastRun.success ? (
                            <XCircle className="h-3 w-3" />
                          ) : (
                            <Clock className="h-3 w-3" />
                          )}
                          <span>{formatRelativeTime(lastRun.started_at)}</span>
                        </span>
                      ) : (
                        <span className="text-slate-500">Never</span>
                      )}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-300 whitespace-nowrap">
                      {wf.step_count} {wf.step_count === 1 ? 'Step' : 'Steps'}
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="flex flex-wrap gap-1">
                        {(wf.tags || []).slice(0, 2).map((t) => (
                          <span
                            key={t}
                            className="px-1.5 py-0.5 rounded bg-slate-800/80 text-slate-400 text-[10px] border border-slate-700/60"
                          >
                            #{t}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="py-2.5 px-4 text-right whitespace-nowrap">
                      <div className="inline-flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedWorkflow(wf);
                            setModalTab('dag');
                          }}
                          className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-lg text-[11px] font-medium text-slate-300 bg-slate-800 hover:bg-slate-700 hover:text-white border border-slate-700/80 transition-colors"
                          title="Inspect DAG topology"
                        >
                          <Network className="h-3 w-3 text-sky-400" />
                          <span>DAG</span>
                        </button>
                        {onScheduleWorkflow && (
                          <button
                            type="button"
                            onClick={() => onScheduleWorkflow(wf.id, {})}
                            className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-lg text-[11px] font-medium text-emerald-300 bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/25 transition-colors"
                            title="Schedule this workflow"
                          >
                            <CalendarClock className="h-3 w-3" />
                            <span>Schedule</span>
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedWorkflow(wf);
                            setModalTab('inputs');
                          }}
                          className="inline-flex items-center space-x-1 px-3 py-1 rounded-lg text-[11px] font-semibold text-white bg-sky-600 hover:bg-sky-500 transition-colors"
                        >
                          <Play className="h-3 w-3 fill-white" />
                          <span>Run</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {filteredWorkflows.map((wf) => {
            const isPinned = pinnedIds.includes(wf.id);
            const lastRun = lastRunMap[wf.id];
            return (
              <div
                key={wf.id}
                className={`group relative flex flex-col justify-between p-4 rounded-2xl bg-slate-900/60 hover:bg-slate-900/90 border transition-all duration-200 hover:shadow-xl hover:shadow-sky-500/5 ${
                  isPinned
                    ? 'border-amber-500/35 hover:border-amber-400/50'
                    : 'border-slate-800/80 hover:border-sky-500/40'
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center space-x-1.5 min-w-0">
                      <div className="p-1.5 rounded-lg bg-sky-500/10 text-sky-400 shrink-0">
                        <Layers className="h-3.5 w-3.5" />
                      </div>
                      <span className="text-[11px] font-mono font-semibold text-slate-500 truncate">
                        v{wf.version}
                      </span>
                      {wf.is_default && (
                        <span
                          className="px-1.5 py-0.5 rounded-full text-[9px] font-mono text-amber-300 bg-amber-500/10 border border-amber-500/20 shrink-0"
                          title="Built-in default template"
                        >
                          Template
                        </span>
                      )}
                    </div>
                    <div className="flex items-center space-x-1.5 shrink-0">
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-mono text-slate-400 bg-slate-800/80 border border-slate-700/60 whitespace-nowrap">
                        {wf.step_count} {wf.step_count === 1 ? 'Step' : 'Steps'}
                      </span>
                      <button
                        type="button"
                        onClick={() => togglePin(wf.id)}
                        aria-label={isPinned ? `Unpin ${wf.name}` : `Pin ${wf.name}`}
                        title={isPinned ? 'Unpin workflow' : 'Pin workflow to top'}
                        className={`p-1 rounded-md transition-colors ${
                          isPinned
                            ? 'text-amber-400 hover:text-amber-300'
                            : 'text-slate-600 hover:text-amber-400'
                        }`}
                      >
                        <Star className={`h-3.5 w-3.5 ${isPinned ? 'fill-amber-400' : ''}`} />
                      </button>
                    </div>
                  </div>

                  <h3 className="text-base font-bold text-slate-100 group-hover:text-sky-300 transition-colors mt-2.5 truncate" title={wf.name}>
                    {wf.name}
                  </h3>
                  <p className="text-xs text-slate-400 mt-1 line-clamp-2 leading-relaxed min-h-[2.25rem]">
                    {wf.description}
                  </p>

                  <div className="mt-3 flex items-center justify-between gap-2 text-[11px]">
                    {lastRun ? (
                      <span
                        className={`inline-flex items-center space-x-1 px-2 py-0.5 rounded-full border ${
                          lastRun.status === 'completed' && lastRun.success
                            ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                            : lastRun.status === 'failed' || !lastRun.success
                            ? 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                            : 'bg-sky-500/10 text-sky-400 border-sky-500/20'
                        }`}
                      >
                        {lastRun.status === 'completed' && lastRun.success ? (
                          <CheckCircle2 className="h-3 w-3" />
                        ) : lastRun.status === 'failed' || !lastRun.success ? (
                          <XCircle className="h-3 w-3" />
                        ) : (
                          <Clock className="h-3 w-3" />
                        )}
                        <span>{formatRelativeTime(lastRun.started_at)}</span>
                      </span>
                    ) : (
                      <span className="text-slate-500">No runs yet</span>
                    )}
                    {Object.keys(wf.profiles || {}).length > 0 && (
                      <span className="px-1.5 py-0.5 rounded text-[10px] font-mono text-indigo-300 bg-indigo-500/10 border border-indigo-500/20 whitespace-nowrap">
                        ⚡ {Object.keys(wf.profiles || {}).length} Profiles
                      </span>
                    )}
                  </div>
                </div>

                <div className="mt-4 pt-3 border-t border-slate-800/60 flex items-center justify-between gap-2">
                  <div className="flex items-center space-x-1 text-[11px] text-slate-500 truncate">
                    <Tag className="h-3 w-3 flex-shrink-0" />
                    <span className="truncate">{wf.tags?.slice(0, 2).join(', ') || 'general'}</span>
                  </div>

                  <div className="flex items-center space-x-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedWorkflow(wf);
                        setModalTab('dag');
                      }}
                      className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded-xl text-[11px] font-medium text-slate-300 bg-slate-800 hover:bg-slate-700 hover:text-white border border-slate-700/80 transition-colors whitespace-nowrap"
                      title="Inspect validation rules and pipeline topology without running"
                    >
                      <Network className="h-3 w-3 text-sky-400" />
                      <span>DAG</span>
                    </button>

                    <button
                      onClick={() => {
                        setSelectedWorkflow(wf);
                        setModalTab('inputs');
                      }}
                      className="inline-flex items-center space-x-1 px-3 py-1.5 rounded-xl text-[11px] font-semibold text-white bg-sky-600 hover:bg-sky-500 shadow-md shadow-sky-600/20 transition-all active:scale-95 whitespace-nowrap"
                    >
                      <Play className="h-3 w-3 fill-white" />
                      <span>Run</span>
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {filteredWorkflows.length === 0 && (
        <div className="p-12 text-center rounded-2xl bg-slate-900/40 border border-slate-800/80 space-y-3">
          <Layers className="h-10 w-10 text-slate-600 mx-auto" />
          <h4 className="text-base font-semibold text-slate-200">No workflows match your view</h4>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            {!showDefaults && defaultCount > 0
              ? `Built-in default templates are currently hidden (${defaultCount} templates available). You can create custom workflows in your repository or click below to show templates.`
              : 'Try clearing your search keyword or selected tag filter.'}
          </p>
          {!showDefaults && defaultCount > 0 && (
            <button
              type="button"
              onClick={() => {
                setShowDefaults(true);
                try {
                  localStorage.setItem('valiant_show_defaults', 'true');
                } catch {
                  // ignore storage errors
                }
              }}
              className="mt-2 inline-flex items-center space-x-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-sky-400 bg-sky-500/10 border border-sky-500/20 hover:bg-sky-500/20 transition-colors"
            >
              <Eye className="h-4 w-4" />
              <span>Show {defaultCount} Built-in Templates</span>
            </button>
          )}
        </div>
      )}

      {/* Run Configuration & Topology Modal */}
      <AccessibleModal
        isOpen={Boolean(selectedWorkflow)}
        onClose={() => {
          setSelectedWorkflow(null);
          setModalTab('inputs');
        }}
        ariaLabel={selectedWorkflow ? `Launch Execution: ${selectedWorkflow.name}` : 'Launch Execution'}
      >
        {selectedWorkflow && (
          <div className={`relative w-full transition-all duration-300 max-h-[92vh] bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl flex flex-col overflow-hidden ${
            modalTab === 'dag' ? 'max-w-7xl 2xl:max-w-[92vw]' : 'max-w-4xl'
          }`}>
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-6 py-4 border-b border-slate-800 bg-slate-950/60">
              <div>
                <span className="text-xs font-mono uppercase text-sky-400 font-semibold">
                  Launch Execution
                </span>
                <h3 className="text-lg font-bold text-slate-100">{selectedWorkflow.name}</h3>
              </div>

              <div className="flex items-center space-x-2">
                {/* Modal View Tabs */}
                <div className="flex items-center space-x-1 bg-slate-950 p-1 rounded-lg border border-slate-800">
                  <button
                    type="button"
                    onClick={() => setModalTab('inputs')}
                    className={`inline-flex items-center space-x-1.5 px-3 py-1 rounded text-xs font-medium transition-colors whitespace-nowrap ${
                      modalTab === 'inputs'
                        ? 'bg-sky-500/20 text-sky-300 border border-sky-500/30'
                        : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    <SlidersHorizontal className="h-3.5 w-3.5 shrink-0" />
                    <span>Inputs & Parameters</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setModalTab('dag')}
                    className={`inline-flex items-center space-x-1.5 px-3 py-1 rounded text-xs font-medium transition-colors whitespace-nowrap ${
                      modalTab === 'dag'
                        ? 'bg-sky-500/20 text-sky-300 border border-sky-500/30'
                        : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    <Network className="h-3.5 w-3.5 shrink-0" />
                    <span>Pipeline Topology DAG</span>
                  </button>
                </div>

                <button
                  type="button"
                  aria-label="Close launch modal"
                  onClick={() => {
                    setSelectedWorkflow(null);
                    setModalTab('inputs');
                  }}
                  className="p-2 text-slate-400 hover:text-slate-200 hover:bg-slate-800 rounded-lg transition-colors ml-2"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-6">
              {modalTab === 'inputs' ? (
                <DynamicInputForm
                  key={`${selectedWorkflow.id}-${activeEnvironment}`}
                  workflowId={selectedWorkflow.id}
                  fields={selectedWorkflow.inputs || []}
                  profiles={selectedWorkflow.profiles}
                  activeEnvironment={activeEnvironment}
                  onSubmit={(values, meta) => {
                    onTriggerRun(selectedWorkflow.id, values, meta);
                    setSelectedWorkflow(null);
                    setModalTab('inputs');
                  }}
                  onScheduleAction={
                    onScheduleWorkflow
                      ? (values) => {
                          const wfId = selectedWorkflow.id;
                          setSelectedWorkflow(null);
                          setModalTab('inputs');
                          onScheduleWorkflow(wfId, values);
                        }
                      : undefined
                  }
                  isLoading={isLoading}
                />
              ) : (
                <div className="space-y-4">
                  <p className="text-xs text-slate-400">
                    Pre-flight dependency graph for <span className="text-slate-200 font-semibold">{selectedWorkflow.name}</span>. Review parallel tiers and dependency paths before starting.
                  </p>
                  <WorkflowDAG steps={selectedWorkflow.steps || []} />
                </div>
              )}
            </div>
          </div>
        )}
      </AccessibleModal>
    </div>
  );
};
