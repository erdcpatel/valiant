import React, { useState, useEffect, useCallback } from 'react';
import {
  X,
  KeyRound,
  Plus,
  Trash2,
  CheckCircle2,
  AlertTriangle,
  Eye,
  EyeOff,
  RefreshCw,
  ShieldCheck,
  Pencil,
  Search,
} from 'lucide-react';
import { CredentialEntry } from '../../types';
import {
  listCredentials,
  saveCredential,
  checkCredential,
  deleteCredential,
} from '../../api';

interface CredentialsModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const CredentialsModal: React.FC<CredentialsModalProps> = ({ isOpen, onClose }) => {
  const [items, setItems] = useState<CredentialEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [checkingTarget, setCheckingTarget] = useState<string | null>(null);
  const [deletingTarget, setDeletingTarget] = useState<string | null>(null);
  const [confirmDeleteTarget, setConfirmDeleteTarget] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [target, setTarget] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [editingTarget, setEditingTarget] = useState<string | null>(null);
  const [lookupTarget, setLookupTarget] = useState('');
  const [lookingUp, setLookingUp] = useState(false);
  const [filterQuery, setFilterQuery] = useState('');

  const loadCredentials = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listCredentials();
      setItems(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load credentials');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    let cancelled = false;
    listCredentials()
      .then((data) => {
        if (!cancelled) {
          setItems(data);
          setError(null);
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : 'Failed to load credentials');
        }
      });
    return () => {
      cancelled = true;
    };
  }, [isOpen]);

  if (!isOpen) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!target.trim() || !username.trim() || !password) {
      setError('Target, username, and password are all required.');
      return;
    }
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const res = await saveCredential({
        target: target.trim(),
        username: username.trim(),
        password,
      });
      setNotice(
        editingTarget
          ? `Updated credential '${res.target}' (${res.username}) in OS Credential Store.`
          : `Stored credential '${res.target}' (${res.username}) in OS Credential Store.`
      );
      setTarget('');
      setUsername('');
      setPassword('');
      setEditingTarget(null);
      await loadCredentials();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to store credential');
    } finally {
      setSaving(false);
    }
  };

  const handleCheck = async (entry: CredentialEntry) => {
    setCheckingTarget(entry.target);
    setError(null);
    setNotice(null);
    try {
      const status = await checkCredential(entry.target, entry.username || undefined);
      setItems((prev) =>
        prev.map((item) =>
          item.target === entry.target ? { ...item, ...status } : item
        )
      );
      setNotice(
        status.available
          ? `Verified '${entry.target}' resolves in OS Credential Store.`
          : `Target '${entry.target}' is missing from OS Credential Store.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Check failed');
    } finally {
      setCheckingTarget(null);
    }
  };

  const handleDelete = async (entry: CredentialEntry) => {
    setDeletingTarget(entry.target);
    setError(null);
    setNotice(null);
    try {
      await deleteCredential(entry.target, entry.username || undefined);
      setNotice(`Deleted credential '${entry.target}' from OS Credential Store.`);
      await loadCredentials();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed');
    } finally {
      setDeletingTarget(null);
    }
  };

  const handleStartEdit = (entry: CredentialEntry) => {
    setEditingTarget(entry.target);
    setTarget(entry.target);
    setUsername(entry.username || '');
    setPassword('');
    setError(null);
    setNotice(null);
  };

  const handleLookupExisting = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = lookupTarget.trim();
    if (!cleaned) return;
    setLookingUp(true);
    setError(null);
    setNotice(null);
    try {
      const status = await checkCredential(cleaned);
      if (status.available) {
        setNotice(`Found '${cleaned}' (${status.username}) in OS Credential Store and added to list.`);
        setLookupTarget('');
        await loadCredentials();
      } else {
        setError(`Target '${cleaned}' was not found in OS Credential Store.`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Lookup failed');
    } finally {
      setLookingUp(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm">
      <div className="relative w-full max-w-3xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-800 flex items-center justify-between bg-slate-950/60">
          <div className="flex items-center space-x-3">
            <div className="h-9 w-9 rounded-xl bg-sky-500/10 border border-sky-500/20 flex items-center justify-center">
              <KeyRound className="h-4 w-4 text-sky-400" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-white">OS Credential Store</h2>
              <p className="text-xs text-slate-400">
                Manage targets stored in Windows Credential Manager, macOS Keychain, or Linux Secret Service.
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
            aria-label="Close credentials manager"
            className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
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

          {/* Add / Update Form */}
          <form
            onSubmit={handleSave}
            className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-4"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                {editingTarget ? `Update Credential: ${editingTarget}` : 'Add or Update Credential'}
              </h3>
              <span className="text-[11px] text-slate-500">
                Passwords are never stored in Valiant databases or returned by the API
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="space-y-1">
                <label
                  htmlFor="cred-target"
                  className="text-[11px] font-semibold uppercase tracking-wider text-slate-400"
                >
                  Target Name
                </label>
                <input
                  id="cred-target"
                  type="text"
                  value={target}
                  onChange={(e) => setTarget(e.target.value)}
                  placeholder="e.g. elk-kibana"
                  className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-sky-500"
                />
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="cred-username"
                  className="text-[11px] font-semibold uppercase tracking-wider text-slate-400"
                >
                  Username
                </label>
                <input
                  id="cred-username"
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="service_account"
                  className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-sky-500"
                />
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="cred-password"
                  className="text-[11px] font-semibold uppercase tracking-wider text-slate-400"
                >
                  Password
                </label>
                <div className="relative">
                  <input
                    id="cred-password"
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter secret..."
                    className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 pr-9 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-sky-500"
                  />
                  <button
                    type="button"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    onClick={() => setShowPassword((prev) => !prev)}
                    className="absolute right-2.5 top-2.5 text-slate-500 hover:text-slate-300"
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>
            </div>

            <div className="flex justify-end space-x-2">
              {editingTarget && (
                <button
                  type="button"
                  onClick={() => {
                    setEditingTarget(null);
                    setTarget('');
                    setUsername('');
                    setPassword('');
                  }}
                  className="px-3.5 py-2 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-300 transition-colors"
                >
                  Cancel
                </button>
              )}
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center space-x-1.5 px-4 py-2 rounded-lg text-xs font-semibold bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white transition-colors"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>{saving ? 'Saving...' : editingTarget ? 'Update in OS Store' : 'Save to OS Store'}</span>
              </button>
            </div>
          </form>

          {/* Link Existing OS Credential */}
          <form onSubmit={handleLookupExisting} className="flex items-center gap-2">
            <div className="relative flex-1">
              <Search className="h-3.5 w-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
              <input
                type="text"
                value={lookupTarget}
                onChange={(e) => setLookupTarget(e.target.value)}
                placeholder="Link existing OS target (e.g. from cmdkey / Keychain)..."
                className="w-full pl-9 pr-3 py-2 bg-slate-950/60 border border-slate-800 rounded-lg text-xs text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-sky-500"
              />
            </div>
            <button
              type="submit"
              disabled={lookingUp || !lookupTarget.trim()}
              className="px-3.5 py-2 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-slate-200 border border-slate-700 transition-colors shrink-0"
            >
              {lookingUp ? 'Checking...' : 'Check & Link'}
            </button>
          </form>

          {/* Registered Credentials Table */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Registered Targets ({items.length})
              </h3>
              <div className="flex items-center gap-2">
                {items.length > 0 && (
                  <div className="relative">
                    <Search className="h-3 w-3 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={filterQuery}
                      onChange={(e) => setFilterQuery(e.target.value)}
                      placeholder="Filter targets..."
                      className="pl-7 pr-2.5 py-1 bg-slate-950/60 border border-slate-800 rounded-md text-xs text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-sky-500 w-44"
                    />
                  </div>
                )}
                <button
                  type="button"
                  onClick={loadCredentials}
                  disabled={loading}
                  className="inline-flex items-center space-x-1.5 text-xs text-slate-400 hover:text-slate-200 transition-colors"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
                  <span>Refresh</span>
                </button>
              </div>
            </div>

            {items.length === 0 ? (
              <div className="p-6 text-center rounded-xl border border-slate-800 bg-slate-950/40 text-xs text-slate-400">
                No credential targets registered yet. Add one above or via{' '}
                <code className="text-sky-400">valiant credentials set &lt;target&gt; --username &lt;user&gt;</code>.
              </div>
            ) : (
              <div className="border border-slate-800 rounded-xl overflow-x-auto">
                <table className="w-full table-fixed text-left text-xs">
                  <thead className="bg-slate-950/70 text-slate-400 uppercase tracking-wider text-[10px]">
                    <tr>
                      <th className="py-2.5 px-4 w-[38%]">Target</th>
                      <th className="py-2.5 px-4 w-[20%]">Username</th>
                      <th className="py-2.5 px-4 w-[16%]">OS Store Status</th>
                      <th className="py-2.5 px-4 w-[26%] text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80 bg-slate-900/50">
                    {items
                      .filter((item) => {
                        const q = filterQuery.trim().toLowerCase();
                        if (!q) return true;
                        return (
                          item.target.toLowerCase().includes(q) ||
                          (item.username || '').toLowerCase().includes(q)
                        );
                      })
                      .map((item) => (
                      <tr key={item.target} className="hover:bg-slate-800/30">
                        <td className="py-3 px-4 font-mono font-semibold text-sky-300">
                          <div className="flex items-center gap-2 min-w-0">
                            <span className="truncate" title={item.target}>
                              {item.target}
                            </span>
                            {item.source === 'os' && (
                              <span className="shrink-0 px-1.5 py-0.5 rounded text-[9px] font-sans font-medium uppercase tracking-wide bg-slate-800 text-slate-400 border border-slate-700">
                                OS Store
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="py-3 px-4 text-slate-200">
                          <span className="block truncate" title={item.username || ''}>
                            {item.username || '-'}
                          </span>
                        </td>
                        <td className="py-3 px-4 whitespace-nowrap">
                          {item.available ? (
                            <span className="inline-flex items-center space-x-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                              <CheckCircle2 className="h-3 w-3" />
                              <span>Available</span>
                            </span>
                          ) : (
                            <span
                              title={item.error || 'Missing in OS credential store'}
                              className="inline-flex items-center space-x-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-rose-500/10 text-rose-400 border border-rose-500/20"
                            >
                              <AlertTriangle className="h-3 w-3" />
                              <span>Missing</span>
                            </span>
                          )}
                        </td>
                        <td className="py-3 px-4 text-right whitespace-nowrap">
                          <div className="inline-flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleStartEdit(item)}
                            className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-medium bg-slate-800 hover:bg-slate-700 text-sky-300 transition-colors"
                          >
                            <Pencil className="h-3 w-3" />
                            <span>Update</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => handleCheck(item)}
                            disabled={checkingTarget === item.target}
                            className="px-2.5 py-1 rounded-md text-[11px] font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors"
                          >
                            {checkingTarget === item.target ? 'Checking...' : 'Check'}
                          </button>
                          {confirmDeleteTarget === item.target ? (
                            <span className="inline-flex items-center space-x-1">
                              <button
                                type="button"
                                onClick={() => {
                                  setConfirmDeleteTarget(null);
                                  void handleDelete(item);
                                }}
                                disabled={deletingTarget === item.target}
                                className="px-2 py-1 rounded-md text-[11px] font-semibold bg-rose-600 hover:bg-rose-500 text-white transition-colors"
                              >
                                Confirm
                              </button>
                              <button
                                type="button"
                                onClick={() => setConfirmDeleteTarget(null)}
                                className="px-2 py-1 rounded-md text-[11px] font-medium bg-slate-800 hover:bg-slate-700 text-slate-300 transition-colors"
                              >
                                Cancel
                              </button>
                            </span>
                          ) : (
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteTarget(item.target)}
                              disabled={deletingTarget === item.target}
                              aria-label={`Delete ${item.target}`}
                              className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-medium bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 border border-rose-500/20 transition-colors"
                            >
                              <Trash2 className="h-3 w-3" />
                              <span>{deletingTarget === item.target ? 'Deleting...' : 'Delete'}</span>
                            </button>
                          )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
