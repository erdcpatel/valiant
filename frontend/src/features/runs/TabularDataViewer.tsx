import React, { useState, useEffect, useMemo } from 'react';
import { createPortal } from 'react-dom';
import { 
  Table, 
  Download, 
  Search, 
  ArrowUpDown, 
  ArrowUp, 
  ArrowDown, 
  ChevronLeft, 
  ChevronRight, 
  ChevronsLeft, 
  ChevronsRight, 
  Database, 
  HardDrive, 
  RefreshCw,
  FileSpreadsheet,
  FileCode,
  Maximize2,
  Minimize2,
  Columns3,
} from 'lucide-react';
import { TabularDataPayload, TabularColumn } from '../../types';
import { fetchStepTabularData, getTabularExportUrl, TabularQueryResponse } from '../../api';

interface TabularDataViewerProps {
  runId: string;
  stepName: string;
  initialPayload?: TabularDataPayload;
  env?: string;
}

export const TabularDataViewer: React.FC<TabularDataViewerProps> = ({
  runId,
  stepName,
  initialPayload,
  env,
}) => {
  const [data, setData] = useState<TabularQueryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Query state
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [sortBy, setSortBy] = useState<string | undefined>(undefined);
  const [sortDesc, setSortDesc] = useState<boolean>(false);
  const [search, setSearch] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [exportMenuOpen, setExportMenuOpen] = useState(false);
  const [columnsMenuOpen, setColumnsMenuOpen] = useState(false);
  const [columnSearch, setColumnSearch] = useState('');
  const [hiddenColumns, setHiddenColumns] = useState<Set<string>>(() => new Set());
  const [isFullscreen, setIsFullscreen] = useState(false);

  // Allow Esc to exit fullscreen tabular view without closing parent StepDetailDrawer
  useEffect(() => {
    if (!isFullscreen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        setIsFullscreen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown, true);
    return () => window.removeEventListener('keydown', onKeyDown, true);
  }, [isFullscreen]);

  // Debounce search
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search);
      setPage(1); // reset to first page on search change
    }, 250);
    return () => clearTimeout(timer);
  }, [search]);

  // Load data via lazy Parquet query API if artifact exists, or fallback to initialPayload
  useEffect(() => {
    let isCancelled = false;

    async function loadData() {
      // If we don't have artifact or failed to fetch, fallback
      setLoading(true);
      setError(null);
      try {
        const res = await fetchStepTabularData(
          runId,
          stepName,
          {
            page,
            pageSize,
            sortBy,
            sortDesc,
            search: debouncedSearch.trim() || undefined,
          },
          env
        );
        if (!isCancelled) {
          setData(res);
        }
      } catch (err: any) {
        if (!isCancelled) {
          // If the backend artifact isn't queryable, use initial preview payload
          if (initialPayload) {
            setData({
              step_name: stepName,
              total_rows: initialPayload.total_rows,
              page: 1,
              page_size: initialPayload.preview_limit || 50,
              total_pages: Math.max(1, Math.ceil(initialPayload.total_rows / Math.max(1, initialPayload.preview_limit || 50))),
              columns: initialPayload.columns,
              rows: initialPayload.preview_rows,
              has_artifact: initialPayload.has_artifact,
              formatted_size: initialPayload.formatted_size,
            });
          } else {
            setError(err.message || 'Failed to query tabular data');
          }
        }
      } finally {
        if (!isCancelled) {
          setLoading(false);
        }
      }
    }

    loadData();
    return () => {
      isCancelled = true;
    };
  }, [runId, stepName, page, pageSize, sortBy, sortDesc, debouncedSearch, env, initialPayload]);

  const handleSort = (colName: string) => {
    if (sortBy === colName) {
      if (!sortDesc) {
        setSortDesc(true);
      } else {
        // clear sort
        setSortBy(undefined);
        setSortDesc(false);
      }
    } else {
      setSortBy(colName);
      setSortDesc(false);
    }
    setPage(1);
  };

  const activeColumns: TabularColumn[] = useMemo(() => {
    if (data?.columns) return data.columns as TabularColumn[];
    if (initialPayload?.columns) return initialPayload.columns;
    return [];
  }, [data, initialPayload]);

  const visibleColumns: TabularColumn[] = useMemo(
    () => activeColumns.filter((c) => !hiddenColumns.has(c.name)),
    [activeColumns, hiddenColumns]
  );

  const toggleColumn = (colName: string) => {
    setHiddenColumns((prev) => {
      const next = new Set(prev);
      if (next.has(colName)) {
        next.delete(colName);
      } else if (activeColumns.length - next.size > 1) {
        next.add(colName);
      }
      return next;
    });
  };

  const rows = data?.rows || initialPayload?.preview_rows || [];
  const totalRows = data?.total_rows ?? initialPayload?.total_rows ?? rows.length;
  const totalPages = data?.total_pages ?? Math.max(1, Math.ceil(totalRows / pageSize));
  const formattedSize = data?.formatted_size || initialPayload?.formatted_size || 'In-Memory';

  const triggerClientDownload = (content: string, mimeType: string, filename: string) => {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleExportFilteredCsv = () => {
    const escapeCsv = (val: any): string => {
      const str = val === null || val === undefined ? '' : typeof val === 'object' ? JSON.stringify(val) : String(val);
      return /[",\n\r]/.test(str) ? `"${str.replace(/"/g, '""')}"` : str;
    };
    const header = visibleColumns.map((c) => escapeCsv(c.name)).join(',');
    const body = rows.map((r) => visibleColumns.map((c) => escapeCsv(r[c.name])).join(',')).join('\n');
    triggerClientDownload(`${header}\n${body}`, 'text/csv;charset=utf-8;', `${stepName}_filtered.csv`);
  };

  const handleExportFilteredJson = () => {
    const projected = rows.map((r) => {
      const obj: Record<string, any> = {};
      visibleColumns.forEach((c) => {
        obj[c.name] = r[c.name];
      });
      return obj;
    });
    triggerClientDownload(JSON.stringify(projected, null, 2), 'application/json;charset=utf-8;', `${stepName}_filtered.json`);
  };

  const getTypeBadge = (col: TabularColumn) => {
    switch (col.category) {
      case 'numeric':
        return <span className="text-[10px] px-1.5 py-0.5 rounded font-mono bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">{col.type}</span>;
      case 'string':
        return <span className="text-[10px] px-1.5 py-0.5 rounded font-mono bg-sky-500/15 text-sky-400 border border-sky-500/30">{col.type}</span>;
      case 'datetime':
        return <span className="text-[10px] px-1.5 py-0.5 rounded font-mono bg-purple-500/15 text-purple-400 border border-purple-500/30">{col.type}</span>;
      case 'boolean':
        return <span className="text-[10px] px-1.5 py-0.5 rounded font-mono bg-amber-500/15 text-amber-400 border border-amber-500/30">{col.type}</span>;
      default:
        return <span className="text-[10px] px-1.5 py-0.5 rounded font-mono bg-slate-800 text-slate-400 border border-slate-700">{col.type}</span>;
    }
  };

  const renderCellValue = (val: any) => {
    if (val === null || val === undefined) {
      return <span className="text-slate-500 italic text-xs">null</span>;
    }
    if (typeof val === 'boolean') {
      return (
        <span className={`text-[11px] px-1.5 py-0.5 rounded font-semibold font-mono ${val ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-500/20 text-rose-300'}`}>
          {val ? 'true' : 'false'}
        </span>
      );
    }
    if (typeof val === 'number') {
      return <span className="font-mono text-emerald-300/90 tabular-nums">{val.toLocaleString()}</span>;
    }
    if (typeof val === 'object') {
      return <span className="font-mono text-xs text-slate-300 truncate max-w-xs">{JSON.stringify(val)}</span>;
    }
    return <span className="truncate max-w-sm">{String(val)}</span>;
  };

  const viewerContent = (
    <div
      className={
        isFullscreen
          ? 'fixed inset-4 z-[70] flex flex-col space-y-3 bg-slate-950 border border-slate-700 rounded-2xl p-5 shadow-2xl'
          : 'flex flex-col h-full space-y-3'
      }
    >
      {/* Top Controls Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-900/80 p-3 rounded-lg border border-slate-800">
        {/* Left: Summary Badges */}
        <div className="flex items-center flex-wrap gap-2">
          <div className="flex items-center space-x-1.5 px-2.5 py-1 rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 text-xs font-medium">
            <Database className="w-3.5 h-3.5" />
            <span>Polars DataFrame</span>
          </div>

          <div className="flex items-center space-x-1.5 px-2.5 py-1 rounded bg-slate-800 text-slate-300 border border-slate-700 text-xs font-mono">
            <Table className="w-3.5 h-3.5 text-sky-400" />
            <span>{totalRows.toLocaleString()} rows × {activeColumns.length} cols</span>
          </div>

          <div className="flex items-center space-x-1.5 px-2.5 py-1 rounded bg-slate-800 text-slate-400 border border-slate-700 text-xs font-mono">
            <HardDrive className="w-3.5 h-3.5 text-amber-400" />
            <span>{formattedSize}</span>
          </div>

          {loading && (
            <div className="flex items-center space-x-1 text-xs text-sky-400 animate-pulse">
              <RefreshCw className="w-3 h-3 animate-spin" />
              <span>Scanning...</span>
            </div>
          )}
        </div>

        {/* Right: Search + Columns + PageSize + Export + Fullscreen */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Quick Filter */}
          <div className="relative">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-500" />
            <input
              type="text"
              placeholder="Search table..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-8 pr-3 py-1 bg-slate-950 border border-slate-800 rounded text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-sky-500 w-36 sm:w-44 transition-colors"
            />
          </div>

          {/* Column Visibility Selector */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setColumnsMenuOpen((prev) => !prev);
                setExportMenuOpen(false);
              }}
              className="flex items-center space-x-1.5 px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded border border-slate-700 text-xs font-medium transition-colors"
            >
              <Columns3 className="w-3.5 h-3.5 text-sky-400" />
              <span>
                Columns ({visibleColumns.length}/{activeColumns.length})
              </span>
            </button>

            {columnsMenuOpen && (
              <div className="absolute right-0 mt-1 w-64 bg-slate-900 border border-slate-700 rounded-lg shadow-2xl p-2 z-50 space-y-2">
                <div className="flex items-center justify-between text-[11px] px-1">
                  <button
                    type="button"
                    onClick={() => setHiddenColumns(new Set())}
                    className="text-sky-400 hover:underline font-medium"
                  >
                    Show All
                  </button>
                  <button
                    type="button"
                    onClick={() => setColumnsMenuOpen(false)}
                    className="text-slate-400 hover:text-slate-200"
                  >
                    Done
                  </button>
                </div>
                {activeColumns.length > 6 && (
                  <input
                    type="text"
                    value={columnSearch}
                    onChange={(e) => setColumnSearch(e.target.value)}
                    placeholder="Filter columns..."
                    className="w-full px-2 py-1 bg-slate-950 border border-slate-800 rounded text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-sky-500"
                  />
                )}
                <div className="max-h-52 overflow-y-auto space-y-0.5">
                  {activeColumns
                    .filter((c) => !columnSearch.trim() || c.name.toLowerCase().includes(columnSearch.trim().toLowerCase()))
                    .map((col) => {
                      const checked = !hiddenColumns.has(col.name);
                      return (
                        <label
                          key={col.name}
                          className="flex items-center space-x-2 px-2 py-1 rounded hover:bg-slate-800 cursor-pointer text-xs text-slate-200"
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleColumn(col.name)}
                            className="h-3.5 w-3.5 rounded border-slate-700 bg-slate-950 text-sky-500"
                          />
                          <span className="truncate font-mono">{col.name}</span>
                        </label>
                      );
                    })}
                </div>
              </div>
            )}
          </div>

          {/* Rows per page */}
          <select
            aria-label="Rows per page"
            value={pageSize}
            onChange={(e) => {
              setPageSize(Number(e.target.value));
              setPage(1);
            }}
            className="bg-slate-950 border border-slate-800 rounded px-2 py-1 text-xs text-slate-300 focus:outline-none focus:border-sky-500"
          >
            <option value={25}>25 / page</option>
            <option value={50}>50 / page</option>
            <option value={100}>100 / page</option>
            <option value={500}>500 / page</option>
          </select>

          {/* Export Dropdown */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setExportMenuOpen(!exportMenuOpen);
                setColumnsMenuOpen(false);
              }}
              className="flex items-center space-x-1.5 px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded border border-slate-700 text-xs font-medium transition-colors"
            >
              <Download className="w-3.5 h-3.5 text-emerald-400" />
              <span>Export</span>
            </button>

            {exportMenuOpen && (
              <div 
                className="absolute right-0 mt-1 w-56 bg-slate-900 border border-slate-700 rounded-lg shadow-2xl py-1 z-50 animate-in fade-in zoom-in-95 duration-100"
                onClick={() => setExportMenuOpen(false)}
              >
                <div className="px-3 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  Filtered View ({rows.length} rows, {visibleColumns.length} cols)
                </div>
                <button
                  type="button"
                  onClick={handleExportFilteredCsv}
                  className="w-full text-left flex items-center space-x-2 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800 hover:text-emerald-400 transition-colors"
                >
                  <FileSpreadsheet className="w-4 h-4 text-emerald-400" />
                  <span>Export Filtered CSV</span>
                </button>
                <button
                  type="button"
                  onClick={handleExportFilteredJson}
                  className="w-full text-left flex items-center space-x-2 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800 hover:text-amber-400 transition-colors"
                >
                  <FileCode className="w-4 h-4 text-amber-400" />
                  <span>Export Filtered JSON</span>
                </button>

                <div className="my-1 border-t border-slate-800" />
                <div className="px-3 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  Full Dataset
                </div>
                <a
                  href={getTabularExportUrl(runId, stepName, 'csv', env)}
                  download={`${stepName}.csv`}
                  className="flex items-center space-x-2 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800 hover:text-emerald-400 transition-colors"
                >
                  <FileSpreadsheet className="w-4 h-4 text-emerald-400" />
                  <span>Download All CSV</span>
                </a>
                <a
                  href={getTabularExportUrl(runId, stepName, 'parquet', env)}
                  download={`${stepName}.parquet`}
                  className="flex items-center space-x-2 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800 hover:text-sky-400 transition-colors"
                >
                  <HardDrive className="w-4 h-4 text-sky-400" />
                  <span>Download All Parquet</span>
                </a>
                <a
                  href={getTabularExportUrl(runId, stepName, 'json', env)}
                  download={`${stepName}.json`}
                  className="flex items-center space-x-2 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800 hover:text-amber-400 transition-colors"
                >
                  <FileCode className="w-4 h-4 text-amber-400" />
                  <span>Download All JSON</span>
                </a>
              </div>
            )}
          </div>

          {/* Fullscreen Toggle */}
          <button
            type="button"
            title={isFullscreen ? 'Exit fullscreen (Esc)' : 'Expand table fullscreen'}
            aria-label={isFullscreen ? 'Exit fullscreen' : 'Expand table fullscreen'}
            onClick={() => {
              setExportMenuOpen(false);
              setColumnsMenuOpen(false);
              setIsFullscreen((prev) => !prev);
            }}
            className="flex items-center space-x-1 px-2 py-1 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded border border-slate-700 text-xs font-medium transition-colors"
          >
            {isFullscreen ? (
              <Minimize2 className="w-3.5 h-3.5 text-sky-400" />
            ) : (
              <Maximize2 className="w-3.5 h-3.5 text-slate-300" />
            )}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 bg-rose-500/10 border border-rose-500/20 text-rose-400 rounded text-xs">
          {error}
        </div>
      )}

      {/* Main Table Grid */}
      <div className="flex-1 min-h-0 border border-slate-800 rounded-lg bg-slate-950 overflow-hidden flex flex-col">
        <div className={`flex-1 overflow-x-auto overflow-y-auto ${isFullscreen ? '' : 'max-h-[520px]'}`}>
          <table className="w-full text-left text-xs border-collapse">
            <thead className="bg-slate-900 sticky top-0 z-10 border-b border-slate-800 shadow-sm">
              <tr>
                <th className="py-2.5 px-3 text-slate-500 font-mono text-[11px] w-12 text-center border-r border-slate-800/80 bg-slate-900 sticky left-0 z-20">
                  #
                </th>
                {visibleColumns.map((col) => {
                  const isSorted = sortBy === col.name;
                  return (
                    <th
                      key={col.name}
                      onClick={() => handleSort(col.name)}
                      className="py-2 px-3.5 text-slate-300 font-semibold cursor-pointer hover:bg-slate-800/70 transition-colors whitespace-nowrap select-none border-r border-slate-800/50"
                    >
                      <div className="flex items-center justify-between space-x-2">
                        <div className="flex items-center space-x-1.5">
                          <span className="text-slate-200">{col.name}</span>
                          {getTypeBadge(col)}
                        </div>
                        <div className="text-slate-500">
                          {isSorted ? (
                            sortDesc ? (
                              <ArrowDown className="w-3.5 h-3.5 text-sky-400" />
                            ) : (
                              <ArrowUp className="w-3.5 h-3.5 text-sky-400" />
                            )
                          ) : (
                            <ArrowUpDown className="w-3 h-3 opacity-30 hover:opacity-100" />
                          )}
                        </div>
                      </div>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono text-slate-300">
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={visibleColumns.length + 1} className="py-12 text-center text-slate-500 italic">
                    {loading ? 'Executing Polars query...' : 'No matching tabular records found'}
                  </td>
                </tr>
              ) : (
                rows.map((row, rowIdx) => {
                  const absoluteRowIdx = (page - 1) * pageSize + rowIdx + 1;
                  return (
                    <tr
                      key={rowIdx}
                      className="hover:bg-slate-900/70 transition-colors group"
                    >
                      <td className="py-2 px-3 text-slate-600 group-hover:text-slate-400 text-center text-[11px] border-r border-slate-800/80 bg-slate-950/80 sticky left-0 z-10">
                        {absoluteRowIdx}
                      </td>
                      {visibleColumns.map((col) => (
                        <td
                          key={col.name}
                          className="py-2 px-3.5 border-r border-slate-800/40 whitespace-nowrap text-xs"
                        >
                          {renderCellValue(row[col.name])}
                        </td>
                      ))}
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Bottom Pagination & Count Ribbon */}
        <div className="bg-slate-900/90 border-t border-slate-800 px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
          <div>
            {totalRows > 0 ? (
              <span>
                Showing rows <span className="font-mono text-slate-200">{((page - 1) * pageSize) + 1}</span> to{' '}
                <span className="font-mono text-slate-200">{Math.min(page * pageSize, totalRows)}</span> of{' '}
                <span className="font-mono text-slate-200">{totalRows.toLocaleString()}</span>
              </span>
            ) : (
              <span>0 rows</span>
            )}
          </div>

          <div className="flex items-center space-x-1.5">
            <button
              onClick={() => setPage(1)}
              disabled={page <= 1 || loading}
              className="p-1 rounded hover:bg-slate-800 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300"
              title="First page"
            >
              <ChevronsLeft className="w-4 h-4" />
            </button>
            <button
              onClick={() => setPage(p => Math.max(1, p - 1))}
              disabled={page <= 1 || loading}
              className="p-1 rounded hover:bg-slate-800 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300"
              title="Previous page"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>

            <span className="px-2 font-mono text-slate-300">
              Page {page} of {totalPages}
            </span>

            <button
              onClick={() => setPage(p => Math.min(totalPages, p + 1))}
              disabled={page >= totalPages || loading}
              className="p-1 rounded hover:bg-slate-800 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300"
              title="Next page"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
            <button
              onClick={() => setPage(totalPages)}
              disabled={page >= totalPages || loading}
              className="p-1 rounded hover:bg-slate-800 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300"
              title="Last page"
            >
              <ChevronsRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );

  if (isFullscreen && typeof document !== 'undefined') {
    return createPortal(
      <>
        <div
          className="fixed inset-0 z-[60] bg-slate-950/85 backdrop-blur-sm"
          onClick={() => setIsFullscreen(false)}
        />
        {viewerContent}
      </>,
      document.body
    );
  }

  return viewerContent;
};
