import React, { useState, useEffect, useCallback } from 'react';
import {
  FileText,
  Image as ImageIcon,
  FileArchive,
  Download,
  Eye,
  RefreshCw,
  FolderOpen,
  X,
} from 'lucide-react';
import { RunArtifactItem } from '../../types';
import {
  listRunArtifacts,
  getRunArtifactFileUrl,
  getRunArtifactsZipUrl,
} from '../../api';

interface RunArtifactsPanelProps {
  runId: string;
  env?: string;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const RunArtifactsPanel: React.FC<RunArtifactsPanelProps> = ({ runId, env }) => {
  const [artifacts, setArtifacts] = useState<RunArtifactItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previewItem, setPreviewItem] = useState<RunArtifactItem | null>(null);
  const [previewText, setPreviewText] = useState<string | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const items = await listRunArtifacts(runId, env);
      setArtifacts(items);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load artifacts');
    } finally {
      setLoading(false);
    }
  }, [runId, env]);

  useEffect(() => {
    let cancelled = false;
    listRunArtifacts(runId, env)
      .then((items) => {
        if (!cancelled) {
          setArtifacts(items);
          setError(null);
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : 'Failed to load artifacts');
        }
      });
    return () => {
      cancelled = true;
    };
  }, [runId, env]);

  const handlePreview = async (item: RunArtifactItem) => {
    setPreviewItem(item);
    setPreviewText(null);
    if (item.preview_kind === 'text') {
      setLoadingPreview(true);
      try {
        const res = await fetch(getRunArtifactFileUrl(runId, item.relative_path, false, env));
        const txt = await res.text();
        setPreviewText(txt.slice(0, 50000));
      } catch {
        setPreviewText('Failed to load preview content.');
      } finally {
        setLoadingPreview(false);
      }
    }
  };

  return (
    <div className="p-5 space-y-4">
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center space-x-2">
          <FolderOpen className="h-4 w-4 text-sky-400" />
          <span className="text-xs font-semibold text-slate-200">
            Run Artifacts ({artifacts.length})
          </span>
          <span className="text-[11px] font-mono text-slate-500">
            .valiant/artifacts/{env || 'dev'}/{runId}/
          </span>
        </div>

        <div className="flex items-center space-x-2">
          <button
            type="button"
            onClick={refresh}
            disabled={loading}
            className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-900 hover:bg-slate-800 text-slate-300 border border-slate-800 transition-colors"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>

          {artifacts.length > 0 && (
            <a
              href={getRunArtifactsZipUrl(runId, env)}
              download
              className="inline-flex items-center space-x-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-sky-600 hover:bg-sky-500 text-white transition-colors"
            >
              <FileArchive className="h-3.5 w-3.5" />
              <span>Download All (.zip)</span>
            </a>
          )}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-xs text-rose-300">
          {error}
        </div>
      )}

      {artifacts.length === 0 ? (
        <div className="p-10 text-center rounded-xl border border-slate-800 bg-slate-950/40 text-xs text-slate-400">
          No local artifact files generated for this run yet.
        </div>
      ) : (
        <div className="border border-slate-800 rounded-xl overflow-hidden">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/70 text-slate-400 uppercase tracking-wider text-[10px]">
              <tr>
                <th className="py-2.5 px-4">File</th>
                <th className="py-2.5 px-4">Type</th>
                <th className="py-2.5 px-4">Size</th>
                <th className="py-2.5 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80 bg-slate-900/50">
              {artifacts.map((item) => (
                <tr key={item.relative_path} className="hover:bg-slate-800/30">
                  <td className="py-2.5 px-4 font-mono text-slate-200 flex items-center space-x-2">
                    {item.preview_kind === 'image' ? (
                      <ImageIcon className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
                    ) : item.extension === 'zip' ? (
                      <FileArchive className="h-3.5 w-3.5 text-amber-400 shrink-0" />
                    ) : (
                      <FileText className="h-3.5 w-3.5 text-sky-400 shrink-0" />
                    )}
                    <span className="truncate">{item.relative_path}</span>
                  </td>
                  <td className="py-2.5 px-4">
                    <span className="px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-slate-800 text-slate-300 border border-slate-700">
                      {item.extension}
                    </span>
                  </td>
                  <td className="py-2.5 px-4 font-mono text-slate-400">
                    {formatBytes(item.size_bytes)}
                  </td>
                  <td className="py-2.5 px-4 text-right space-x-2">
                    {item.is_previewable && (
                      <button
                        type="button"
                        onClick={() => void handlePreview(item)}
                        className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors"
                      >
                        <Eye className="h-3 w-3" />
                        <span>View</span>
                      </button>
                    )}
                    <a
                      href={getRunArtifactFileUrl(runId, item.relative_path, true, env)}
                      download={item.name}
                      className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-medium bg-sky-500/10 hover:bg-sky-500/20 text-sky-300 border border-sky-500/20 transition-colors"
                    >
                      <Download className="h-3 w-3" />
                      <span>Download</span>
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Inline Preview Drawer */}
      {previewItem && (
        <div className="rounded-xl border border-slate-700 bg-slate-950/80 overflow-hidden">
          <div className="px-4 py-2.5 border-b border-slate-800 flex items-center justify-between bg-slate-900/80">
            <span className="text-xs font-mono font-semibold text-sky-300">
              Preview: {previewItem.relative_path}
            </span>
            <button
              type="button"
              onClick={() => {
                setPreviewItem(null);
                setPreviewText(null);
              }}
              aria-label="Close preview"
              className="p-1 rounded text-slate-400 hover:text-white"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="p-4 max-h-96 overflow-auto">
            {previewItem.preview_kind === 'image' ? (
              <img
                src={getRunArtifactFileUrl(runId, previewItem.relative_path, false, env)}
                alt={previewItem.name}
                className="max-w-full rounded-lg border border-slate-800"
              />
            ) : loadingPreview ? (
              <p className="text-xs text-slate-400">Loading preview...</p>
            ) : (
              <pre className="text-xs font-mono text-slate-200 whitespace-pre-wrap break-words">
                {previewText}
              </pre>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
