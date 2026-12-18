import React, { useState, useEffect, useCallback } from 'react';
import {
  X,
  SlidersHorizontal,
  Plus,
  Trash2,
  AlertTriangle,
  ShieldCheck,
  RefreshCw,
} from 'lucide-react';
import { SharedConfigEntry } from '../../types';
import {
  listSharedConfig,
  upsertSharedConfig,
  deleteSharedConfig,
} from '../../api';

interface ConfigModalProps {
  isOpen: boolean;
  onClose: () => void;
  activeEnvironment?: string;
}

export const ConfigModal: React.FC<ConfigModalProps> = ({
  isOpen,
  onClose,
  activeEnvironment = 'dev',
}) => {
  const [entries, setEntries] = useState<Record<string, SharedConfigEntry>>({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [confirmDeleteKey, setConfirmDeleteKey] = useState<string | null>(null);

  const [keyName, setKeyName] = useState('');
  const [jsonValue, setJsonValue] = useState('[\n  "us-east-1",\n  "eu-west-1"\n]');
  const [description, setDescription] = useState('');
  const [scope, setScope] = useState<'env' | 'common' | 'local'>('env');

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listSharedConfig();
      setEntries(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load shared config');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    let cancelled = false;
    listSharedConfig()
      .then((data) => {
        if (!cancelled) {
          setEntries(data);
          setError(null);
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : 'Failed to load shared config');
        }
      });
    return () => {
      cancelled = true;
    };
  }, [isOpen, activeEnvironment]);

  if (!isOpen) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanedKey = keyName.trim();
    if (!cleanedKey) {
      setError('Config key is required.');
      return;
    }
    let parsed: any;
    try {
      parsed = JSON.parse(jsonValue);
    } catch {
      setError('Value must be valid JSON (e.g. ["a", "b"] or {"us-east-1": ["eks-1"]}).');
      return;
    }

    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      await upsertSharedConfig(cleanedKey, parsed, description, scope);
      setNotice(`Saved shared config '${cleanedKey}' (${scope === 'common' ? 'common' : scope === 'local' ? `local:${activeEnvironment}` : activeEnvironment}).`);
      setKeyName('');
      setDescription('');
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save config');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (k: string) => {
    setError(null);
    setNotice(null);
    try {
      await deleteSharedConfig(k);
      setNotice(`Deleted shared config '${k}'.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed');
    }
  };

  const keys = Object.keys(entries).sort();

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm">
      <div className="relative w-full max-w-3xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh]">
        <div className="px-6 py-4 border-b border-slate-800 flex items-center justify-between bg-slate-950/60">
          <div className="flex items-center space-x-3">
            <div className="h-9 w-9 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center">
              <SlidersHorizontal className="h-4 w-4 text-indigo-400" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-white">
                Shared Workflow Config & Metadata{' '}
                <span className="ml-1.5 px-2 py-0.5 text-[10px] font-mono uppercase rounded-full bg-slate-800 text-sky-300 border border-slate-700">
                  {activeEnvironment}
                </span>
              </h2>
              <p className="text-xs text-slate-400">
                Layered config (<code className="text-sky-300">config/config.common.json</code> → <code className="text-sky-300">config/config.{activeEnvironment}.json</code> → <code className="text-sky-300">.valiant/config.{activeEnvironment}.json</code>).
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              setNotice(null);
              setError(null);
              onClose();
            }}
            aria-label="Close shared config"
            className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-6">
          {error && (
            <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-xs text-rose-300 flex items-center space-x-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
              <span>{error}</span>
            </div>
          )}
          {notice && (
            <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-300 flex items-center space-x-2">
              <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-400" />
              <span>{notice}</span>
            </div>
          )}

          <form onSubmit={handleSave} className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
              Add or Update Shared Metadata Key
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="space-y-1">
                <label htmlFor="cfg-key" className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Config Key
                </label>
                <input
                  id="cfg-key"
                  type="text"
                  value={keyName}
                  onChange={(e) => setKeyName(e.target.value)}
                  placeholder="e.g. regions or clusters_by_region"
                  className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-sky-500 font-mono"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="cfg-scope" className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Target Layer
                </label>
                <select
                  id="cfg-scope"
                  value={scope}
                  onChange={(e) => setScope(e.target.value as 'env' | 'common' | 'local')}
                  className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-sky-500"
                >
                  <option value="env">{activeEnvironment.toUpperCase()} (config/config.{activeEnvironment}.json)</option>
                  <option value="common">Common (config/config.common.json)</option>
                  <option value="local">Local Override (.valiant/config.{activeEnvironment}.json)</option>
                </select>
              </div>
              <div className="space-y-1">
                <label htmlFor="cfg-desc" className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Description
                </label>
                <input
                  id="cfg-desc"
                  type="text"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Used by deployment and audit workflows"
                  className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-sky-500"
                />
              </div>
            </div>

            <div className="space-y-1">
              <label htmlFor="cfg-val" className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                JSON Value (List, Object, or Map)
              </label>
              <textarea
                id="cfg-val"
                rows={4}
                value={jsonValue}
                onChange={(e) => setJsonValue(e.target.value)}
                className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-xs font-mono text-slate-100 focus:outline-none focus:border-sky-500"
              />
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center space-x-1.5 px-4 py-2 rounded-lg text-xs font-semibold bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white transition-colors"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>{saving ? 'Saving...' : 'Save Config'}</span>
              </button>
            </div>
          </form>

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Shared Config Keys ({keys.length})
              </h3>
              <button
                type="button"
                onClick={refresh}
                disabled={loading}
                className="inline-flex items-center space-x-1.5 text-xs text-slate-400 hover:text-slate-200"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
                <span>Refresh</span>
              </button>
            </div>

            {keys.length === 0 ? (
              <div className="p-6 text-center rounded-xl border border-slate-800 bg-slate-950/40 text-xs text-slate-400">
                No shared config keys defined yet.
              </div>
            ) : (
              <div className="space-y-2">
                {keys.map((k) => {
                  const item = entries[k];
                  return (
                    <div
                      key={k}
                      className="p-3.5 rounded-xl bg-slate-950/50 border border-slate-800 flex items-start justify-between gap-4"
                    >
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex items-center space-x-2">
                          <span className="font-mono text-xs font-semibold text-sky-300">{k}</span>
                          {item.source && (
                            <span className="px-1.5 py-0.5 rounded text-[10px] font-mono uppercase bg-slate-800 text-slate-300 border border-slate-700">
                              {item.source}
                            </span>
                          )}
                          {item.description && (
                            <span className="text-[11px] text-slate-400 truncate">— {item.description}</span>
                          )}
                        </div>
                        <pre className="text-[11px] font-mono text-slate-300 bg-slate-900/80 rounded-lg p-2 overflow-x-auto max-h-28">
                          {JSON.stringify(item.value, null, 2)}
                        </pre>
                      </div>
                      {confirmDeleteKey === k ? (
                        <span className="inline-flex items-center space-x-1 shrink-0">
                          <button
                            type="button"
                            onClick={() => {
                              setConfirmDeleteKey(null);
                              void handleDelete(k);
                            }}
                            className="px-2 py-1 rounded-md text-[11px] font-semibold bg-rose-600 hover:bg-rose-500 text-white"
                          >
                            Confirm
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteKey(null)}
                            className="px-2 py-1 rounded-md text-[11px] font-medium bg-slate-800 hover:bg-slate-700 text-slate-300"
                          >
                            Cancel
                          </button>
                        </span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteKey(k)}
                          aria-label={`Delete ${k}`}
                          className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-medium bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 border border-rose-500/20 shrink-0"
                        >
                          <Trash2 className="h-3 w-3" />
                          <span>Delete</span>
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
