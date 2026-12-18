import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import { ChevronDown, Search, Loader2, Check, RefreshCw } from 'lucide-react';
import { InputFieldSchema, OptionItem } from '../../types';
import { resolveInputOptions } from '../../api';

interface SearchableSelectProps {
  id: string;
  field: InputFieldSchema;
  workflowId?: string;
  activeEnvironment?: string;
  value: string;
  formValues: Record<string, any>;
  isError?: boolean;
  onChange: (val: string) => void;
}

export const SearchableSelect: React.FC<SearchableSelectProps> = ({
  id,
  field,
  workflowId,
  activeEnvironment = 'dev',
  value,
  formValues,
  isError = false,
  onChange,
}) => {
  const isDynamic = Boolean(field.options_resolver || field.options_source || field.depends_on);
  const parentValue = field.depends_on ? String(formValues[field.depends_on] ?? '') : undefined;

  const staticItems: OptionItem[] = useMemo(
    () => (field.options || []).map((opt) => ({ value: opt, label: opt })),
    [field.options]
  );

  const [items, setItems] = useState<OptionItem[]>(staticItems);
  const [loading, setLoading] = useState(false);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [isOpen, setIsOpen] = useState(false);
  const [search, setSearch] = useState('');
  const containerRef = useRef<HTMLDivElement>(null);

  const formValuesRef = useRef(formValues);
  useEffect(() => {
    formValuesRef.current = formValues;
  }, [formValues]);

  const fetchOptions = useCallback(
    async (depVal?: string) => {
      if (!isDynamic || !workflowId) {
        setItems(staticItems);
        return;
      }
      setLoading(true);
      setFetchError(null);
      try {
        const resolved = await resolveInputOptions(workflowId, field.name, {
          dependsValue: depVal,
          formValues: formValuesRef.current,
          env: activeEnvironment,
        });
        setItems(resolved);
      } catch (err) {
        setFetchError(err instanceof Error ? err.message : 'Failed to load options');
        setItems(staticItems);
      } finally {
        setLoading(false);
      }
    },
    [isDynamic, workflowId, field.name, activeEnvironment, staticItems]
  );

  useEffect(() => {
    if (!isDynamic || !workflowId) return;
    let cancelled = false;
    resolveInputOptions(workflowId, field.name, {
      dependsValue: parentValue,
      formValues: formValuesRef.current,
      env: activeEnvironment,
    })
      .then((resolved) => {
        if (!cancelled) {
          setItems(resolved);
          setFetchError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setFetchError(err instanceof Error ? err.message : 'Failed to load options');
          setItems(staticItems);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [isDynamic, workflowId, field.name, parentValue, activeEnvironment, staticItems]);

  useEffect(() => {
    const handleClickOutside = (ev: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(ev.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const filteredItems = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) || item.value.toLowerCase().includes(q)
    );
  }, [items, search]);

  const selectedLabel = useMemo(() => {
    if (!value) return '';
    const match = items.find((i) => i.value === value);
    return match ? match.label : value;
  }, [items, value]);

  return (
    <div ref={containerRef} className="relative">
      <div className="flex items-center space-x-1.5">
        <button
          id={id}
          type="button"
          aria-label={field.label || field.name}
          aria-expanded={isOpen}
          onClick={() => setIsOpen((prev) => !prev)}
          className={`w-full flex items-center justify-between bg-slate-900 border ${
            isError ? 'border-rose-500' : 'border-slate-800'
          } rounded-lg px-3.5 py-2.5 text-sm text-left focus:outline-none focus:border-sky-500 focus:ring-1 focus:ring-sky-500 transition-colors`}
        >
          <span className={selectedLabel ? 'text-slate-100 truncate' : 'text-slate-500 truncate'}>
            {loading
              ? 'Loading options...'
              : selectedLabel || `Select ${field.label || field.name}...`}
          </span>
          {loading ? (
            <Loader2 className="h-4 w-4 text-sky-400 animate-spin shrink-0" />
          ) : (
            <ChevronDown className="h-4 w-4 text-slate-400 shrink-0" />
          )}
        </button>

        {isDynamic && (
          <button
            type="button"
            title="Refresh options"
            aria-label={`Refresh ${field.label || field.name} options`}
            onClick={() => void fetchOptions(parentValue)}
            className="p-2.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-400 hover:text-sky-400 hover:border-slate-700 transition-colors shrink-0"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        )}
      </div>

      {isOpen && (
        <div className="absolute z-50 mt-1.5 w-full rounded-xl bg-slate-900 border border-slate-700 shadow-2xl overflow-hidden">
          <div className="p-2 border-b border-slate-800 flex items-center space-x-2 bg-slate-950/60">
            <Search className="h-3.5 w-3.5 text-slate-500 shrink-0" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={`Search ${items.length} option(s)...`}
              autoFocus
              className="w-full bg-transparent text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none"
            />
          </div>

          <div className="max-h-56 overflow-y-auto py-1">
            {fetchError ? (
              <div className="px-3 py-2 text-xs text-rose-400">{fetchError}</div>
            ) : filteredItems.length === 0 ? (
              <div className="px-3 py-3 text-xs text-slate-500 text-center">
                {field.depends_on && !parentValue
                  ? `Select '${field.depends_on}' first`
                  : 'No matching options'}
              </div>
            ) : (
              filteredItems.map((item) => {
                const isSelected = item.value === value;
                return (
                  <button
                    key={item.value}
                    type="button"
                    onClick={() => {
                      onChange(item.value);
                      setIsOpen(false);
                      setSearch('');
                    }}
                    className={`w-full px-3 py-2 text-left text-xs flex items-center justify-between transition-colors ${
                      isSelected
                        ? 'bg-sky-500/15 text-sky-300 font-semibold'
                        : 'text-slate-200 hover:bg-slate-800'
                    }`}
                  >
                    <span className="truncate">{item.label}</span>
                    {isSelected && <Check className="h-3.5 w-3.5 text-sky-400 shrink-0" />}
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
};
