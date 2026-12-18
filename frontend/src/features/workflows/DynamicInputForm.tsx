import React, { useState, useEffect, useMemo, useRef } from 'react';
import { InputFieldSchema } from '../../types';
import { SearchableSelect } from './SearchableSelect';
import {
  Eye,
  EyeOff,
  Play,
  AlertCircle,
  ShieldAlert,
  RotateCcw,
  ChevronDown,
  ChevronRight,
  CalendarClock,
} from 'lucide-react';

interface DynamicInputFormProps {
  workflowId?: string;
  fields: InputFieldSchema[];
  profiles?: Record<string, Record<string, any>>;
  activeEnvironment?: string;
  onSubmit: (values: Record<string, any>, meta?: { environment?: string; profile?: string }) => void;
  isLoading?: boolean;
  submitLabel?: string;
  initialValues?: Record<string, any>;
  onValuesChange?: (values: Record<string, any>) => void;
  hideSubmit?: boolean;
  onScheduleAction?: (values: Record<string, any>) => void;
}

function storageKeyFor(workflowId: string | undefined, env: string): string | null {
  if (!workflowId) return null;
  return `valiant_inputs:${env}:${workflowId}`;
}

function loadRememberedValues(
  workflowId: string | undefined,
  env: string,
  fields: InputFieldSchema[]
): Record<string, any> {
  const key = storageKeyFor(workflowId, env);
  if (!key) return {};
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return {};
    const allowed = new Set(
      fields
        .filter((f) => f.remember !== false && f.type !== 'password' && !f.sensitive)
        .map((f) => f.name)
    );
    const out: Record<string, any> = {};
    Object.entries(parsed).forEach(([k, v]) => {
      if (allowed.has(k)) out[k] = v;
    });
    return out;
  } catch {
    return {};
  }
}

function buildInitialValues(
  fields: InputFieldSchema[],
  profiles: Record<string, Record<string, any>>,
  profileKey: string
): Record<string, any> {
  const initial: Record<string, any> = {};
  fields.forEach((f) => {
    if (f.default !== undefined && f.default !== null) {
      initial[f.name] = f.default;
    } else if (f.type === 'select' && f.options && f.options.length > 0) {
      initial[f.name] = f.options[0];
    } else if (f.type === 'boolean') {
      initial[f.name] = false;
    } else {
      initial[f.name] = '';
    }
  });
  const profValues = profiles[profileKey];
  if (profValues) {
    Object.entries(profValues).forEach(([k, v]) => {
      initial[k] = v;
    });
  }
  return initial;
}

export const DynamicInputForm: React.FC<DynamicInputFormProps> = ({
  workflowId,
  fields,
  profiles = {},
  activeEnvironment = 'dev',
  onSubmit,
  isLoading = false,
  initialValues,
  onValuesChange,
  hideSubmit = false,
  onScheduleAction,
}) => {
  const [values, setValues] = useState<Record<string, any>>(() => ({
    ...buildInitialValues(fields, profiles, activeEnvironment),
    ...loadRememberedValues(workflowId, activeEnvironment, fields),
    ...(initialValues || {}),
  }));
  const [showPassword, setShowPassword] = useState<Record<string, boolean>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [selectedProfile] = useState<string>(activeEnvironment);
  const [prodConfirmed, setProdConfirmed] = useState<boolean>(false);
  const [showAdvanced, setShowAdvanced] = useState<boolean>(false);

  const primaryFields = useMemo(() => fields.filter((f) => !f.advanced), [fields]);
  const advancedFields = useMemo(() => fields.filter((f) => !!f.advanced), [fields]);
  const hasAdvancedError = useMemo(
    () => advancedFields.some((f) => !!errors[f.name]),
    [advancedFields, errors]
  );
  const isAdvancedExpanded = showAdvanced || hasAdvancedError;

  const onValuesChangeRef = useRef(onValuesChange);
  useEffect(() => {
    onValuesChangeRef.current = onValuesChange;
  }, [onValuesChange]);

  // Persist non-sensitive remembered inputs in browser localStorage and notify parent if requested
  useEffect(() => {
    onValuesChangeRef.current?.(values);
    const key = storageKeyFor(workflowId, activeEnvironment);
    if (!key) return;
    try {
      const toSave: Record<string, any> = {};
      fields.forEach((f) => {
        if (f.remember !== false && f.type !== 'password' && !f.sensitive) {
          toSave[f.name] = values[f.name];
        }
      });
      localStorage.setItem(key, JSON.stringify(toSave));
    } catch {
      // ignore storage quota errors
    }
  }, [values, workflowId, activeEnvironment, fields]);

  // The active environment from the top navbar is the single source of truth
  const isProd = activeEnvironment === 'prod';

  // Never pass password or sensitive fields in dynamic option query strings
  const nonSensitiveValues = useMemo(() => {
    const safe: Record<string, any> = {};
    fields.forEach((f) => {
      if (f.type !== 'password' && !f.sensitive && values[f.name] !== undefined) {
        safe[f.name] = values[f.name];
      }
    });
    return safe;
  }, [fields, values]);

  const handleChange = (name: string, val: any) => {
    setValues((prev) => {
      const next: Record<string, any> = { ...prev, [name]: val };
      // Clear dependent child selections when parent changes
      fields.forEach((f) => {
        if (f.depends_on === name) {
          next[f.name] = '';
        }
      });
      return next;
    });
    if (errors[name]) {
      setErrors((prev) => {
        const copy = { ...prev };
        delete copy[name];
        return copy;
      });
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const newErrors: Record<string, string> = {};

    fields.forEach((f) => {
      const val = values[f.name];
      if (f.required && (val === undefined || val === '' || val === null)) {
        newErrors[f.name] = `${f.label || f.name} is required`;
      }
      if (f.type === 'number' && val !== '' && val !== undefined && val !== null) {
        const num = Number(val);
        if (f.min_value !== undefined && f.min_value !== null && num < f.min_value) {
          newErrors[f.name] = `Minimum allowed is ${f.min_value}`;
        }
        if (f.max_value !== undefined && f.max_value !== null && num > f.max_value) {
          newErrors[f.name] = `Maximum allowed is ${f.max_value}`;
        }
      }
    });

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    if (isProd && !prodConfirmed) {
      setErrors({ _form: 'Please check the confirmation box to authorize this production run.' });
      return;
    }

    onSubmit(values, {
      environment: activeEnvironment,
      profile: selectedProfile,
    });
  };

  const WrapperTag = hideSubmit ? 'div' : 'form';
  const wrapperProps = hideSubmit ? {} : { onSubmit: handleSubmit };

  return (
    <WrapperTag {...wrapperProps} className={hideSubmit ? 'space-y-4' : 'space-y-6'}>
      {/* Environment Context Banner */}
      {!hideSubmit && (
      <div className="p-3.5 rounded-2xl bg-slate-950/70 border border-slate-800/80 flex items-center justify-between text-xs">
        <div className="flex items-center space-x-2.5">
          <span
            className={`h-2.5 w-2.5 rounded-full ${
              activeEnvironment === 'prod'
                ? 'bg-rose-400 ring-4 ring-rose-500/20'
                : activeEnvironment === 'uat'
                ? 'bg-amber-400 ring-4 ring-amber-500/20'
                : 'bg-emerald-400 ring-4 ring-emerald-500/20'
            }`}
          />
          <div>
            <span className="font-semibold text-slate-200">
              Target Environment: <span className="font-mono uppercase">{activeEnvironment}</span>
            </span>
            <span className="text-slate-500 text-[11px] ml-2 font-mono">
              (valiant_{activeEnvironment}.db)
            </span>
          </div>
        </div>
        {profiles[activeEnvironment] && (
          <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-slate-800 text-slate-300 border border-slate-700">
            ✓ Auto-applied {activeEnvironment.toUpperCase()} defaults
          </span>
        )}
      </div>
      )}

      {/* Production Safeguard Warning */}
      {!hideSubmit && isProd && (
        <div className="p-4 rounded-2xl bg-rose-950/30 border border-rose-500/30 space-y-3 animate-fadeIn">
          <div className="flex items-start space-x-3">
            <ShieldAlert className="h-5 w-5 text-rose-400 flex-shrink-0 mt-0.5" />
            <div>
              <h4 className="text-sm font-bold text-rose-200">
                Production Guardrails Active
              </h4>
              <p className="text-xs text-rose-300/80 mt-0.5 leading-relaxed">
                This workflow run will execute against live systems and record audit logs into{' '}
                <span className="font-mono text-rose-200 font-semibold">valiant_prod.db</span>.
              </p>
            </div>
          </div>

          <label className="flex items-center space-x-2.5 pt-1 text-xs text-rose-200 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={prodConfirmed}
              onChange={(e) => {
                setProdConfirmed(e.target.checked);
                if (errors._form) {
                  setErrors((prev) => {
                    const copy = { ...prev };
                    delete copy._form;
                    return copy;
                  });
                }
              }}
              className="h-4 w-4 rounded border-rose-500/50 bg-slate-900 text-rose-600 focus:ring-rose-500 focus:ring-offset-slate-900"
            />
            <span className="font-medium">
              I understand and explicitly authorize execution in the PRODUCTION environment.
            </span>
          </label>
        </div>
      )}

      {/* Input Parameters Form Fields */}
      {fields.length === 0 ? (
        <div className="p-6 text-center text-slate-400 bg-slate-900/40 rounded-xl border border-slate-800">
          <p className="text-sm">This workflow requires no additional parameters.</p>
        </div>
      ) : (() => {
        const renderField = (field: InputFieldSchema) => {
            const isError = !!errors[field.name];
            const inputId = `input-${field.name}`;
            const fieldLabel = field.label || field.name;

            return (
              <div
                key={field.name}
                className={`space-y-1.5 ${field.type === 'checkbox' ? 'md:col-span-2' : ''}`}
              >
                <div className="flex items-center justify-between">
                  <label
                    htmlFor={inputId}
                    className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center space-x-1"
                  >
                    <span>{fieldLabel}</span>
                    {field.required && <span className="text-rose-400">*</span>}
                  </label>
                </div>

                {field.type === 'select' ? (
                  field.searchable ||
                  field.options_resolver ||
                  field.options_source ||
                  field.depends_on ||
                  (field.options?.length ?? 0) > 8 ? (
                    <SearchableSelect
                      id={inputId}
                      field={field}
                      workflowId={workflowId}
                      activeEnvironment={activeEnvironment}
                      value={String(values[field.name] ?? '')}
                      formValues={nonSensitiveValues}
                      isError={isError}
                      onChange={(val) => handleChange(field.name, val)}
                    />
                  ) : (
                    <select
                      id={inputId}
                      aria-label={fieldLabel}
                      value={values[field.name] ?? ''}
                      onChange={(e) => handleChange(field.name, e.target.value)}
                      className={`w-full bg-slate-900 border ${
                        isError ? 'border-rose-500' : 'border-slate-800'
                      } rounded-lg px-3.5 py-2.5 text-sm text-slate-100 focus:outline-none focus:border-sky-500 focus:ring-1 focus:ring-sky-500 transition-colors`}
                    >
                      {field.options?.map((opt) => (
                        <option key={opt} value={opt}>
                          {opt}
                        </option>
                      ))}
                    </select>
                  )
                ) : field.type === 'checkbox' ? (
                  <label
                    htmlFor={inputId}
                    className="flex items-center space-x-2.5 pt-1 text-sm text-slate-200 cursor-pointer"
                  >
                    <input
                      id={inputId}
                      type="checkbox"
                      checked={!!values[field.name]}
                      onChange={(e) => handleChange(field.name, e.target.checked)}
                      className="h-4 w-4 rounded border-slate-700 bg-slate-900 text-sky-500 focus:ring-sky-500 focus:ring-offset-slate-900"
                    />
                    <span className="text-xs text-slate-300">{field.help_text || 'Enable option'}</span>
                  </label>
                ) : field.type === 'password' ? (
                  <div className="relative">
                    <input
                      id={inputId}
                      type={showPassword[field.name] ? 'text' : 'password'}
                      value={values[field.name] ?? ''}
                      onChange={(e) => handleChange(field.name, e.target.value)}
                      placeholder="Enter secret..."
                      className={`w-full bg-slate-900 border ${
                        isError ? 'border-rose-500' : 'border-slate-800'
                      } rounded-lg px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-sky-500 focus:ring-1 focus:ring-sky-500 transition-colors pr-10`}
                    />
                    <button
                      type="button"
                      aria-label={showPassword[field.name] ? `Hide ${fieldLabel}` : `Show ${fieldLabel}`}
                      onClick={() =>
                        setShowPassword((prev) => ({
                          ...prev,
                          [field.name]: !prev[field.name],
                        }))
                      }
                      className="absolute right-3 top-2.5 text-slate-500 hover:text-slate-300"
                    >
                      {showPassword[field.name] ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                ) : field.type === 'number' ? (
                  <input
                    id={inputId}
                    type="number"
                    value={values[field.name] ?? ''}
                    onChange={(e) =>
                      handleChange(
                        field.name,
                        e.target.value === '' ? '' : Number(e.target.value)
                      )
                    }
                    placeholder="0"
                    className={`w-full bg-slate-900 border ${
                      isError ? 'border-rose-500' : 'border-slate-800'
                    } rounded-lg px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-sky-500 focus:ring-1 focus:ring-sky-500 transition-colors font-mono`}
                  />
                ) : field.type === 'boolean' ? (
                  <label htmlFor={inputId} className="inline-flex items-center space-x-2 cursor-pointer py-1">
                    <input
                      id={inputId}
                      type="checkbox"
                      checked={Boolean(values[field.name])}
                      onChange={(e) => handleChange(field.name, e.target.checked)}
                      className="rounded bg-slate-800 border-slate-700 text-sky-500 focus:ring-sky-500 h-4 w-4"
                    />
                    <span className="text-xs text-slate-300">{field.help_text || 'Enable option'}</span>
                  </label>
                ) : field.type === 'json' ? (
                  <textarea
                    id={inputId}
                    rows={3}
                    value={typeof values[field.name] === 'string' ? values[field.name] : JSON.stringify(values[field.name] ?? '', null, 2)}
                    onChange={(e) => handleChange(field.name, e.target.value)}
                    placeholder='{"key": "value"}'
                    className={`w-full bg-slate-900 border ${
                      isError ? 'border-rose-500' : 'border-slate-800'
                    } rounded-lg px-3.5 py-2 text-xs font-mono text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-sky-500 focus:ring-1 focus:ring-sky-500 transition-colors`}
                  />
                ) : (
                  <input
                    id={inputId}
                    type={field.type === 'email' ? 'email' : field.type === 'date' ? 'date' : 'text'}
                    value={values[field.name] ?? ''}
                    onChange={(e) => handleChange(field.name, e.target.value)}
                    placeholder={`Enter ${fieldLabel}`}
                    className={`w-full bg-slate-900 border ${
                      isError ? 'border-rose-500' : 'border-slate-800'
                    } rounded-lg px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-sky-500 focus:ring-1 focus:ring-sky-500 transition-colors`}
                  />
                )}

                {field.help_text && field.type !== 'checkbox' && field.type !== 'boolean' && (
                  <p className="text-[11px] text-slate-400 leading-relaxed">
                    {field.help_text}
                  </p>
                )}

                {isError && (
                  <p className="text-xs text-rose-400 flex items-center space-x-1 pt-0.5">
                    <AlertCircle className="h-3 w-3" />
                    <span>{errors[field.name]}</span>
                  </p>
                )}
              </div>
            );
        };

        return (
          <div className="space-y-5">
            {primaryFields.length > 0 && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                {primaryFields.map(renderField)}
              </div>
            )}

            {advancedFields.length > 0 && (
              <div className="rounded-xl border border-slate-800 bg-slate-950/40 overflow-hidden">
                <button
                  type="button"
                  onClick={() => setShowAdvanced((prev) => !prev)}
                  aria-expanded={isAdvancedExpanded}
                  className="w-full px-4 py-3 flex items-center justify-between text-xs font-semibold text-slate-300 hover:text-white hover:bg-slate-900/60 transition-colors"
                >
                  <span className="flex items-center space-x-2">
                    {isAdvancedExpanded ? (
                      <ChevronDown className="h-4 w-4 text-sky-400" />
                    ) : (
                      <ChevronRight className="h-4 w-4 text-slate-400" />
                    )}
                    <span>Additional / Advanced Parameters ({advancedFields.length})</span>
                  </span>
                  <span className="text-[11px] font-normal text-slate-500">
                    {isAdvancedExpanded ? 'Hide defaults' : 'Show defaults'}
                  </span>
                </button>

                {isAdvancedExpanded && (
                  <div className="p-4 pt-2 border-t border-slate-800/80 grid grid-cols-1 md:grid-cols-2 gap-5">
                    {advancedFields.map(renderField)}
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })()}

      {errors._form && (
        <p className="text-xs text-rose-400 flex items-center space-x-1.5 p-3 rounded-xl bg-rose-500/10 border border-rose-500/20">
          <AlertCircle className="h-4 w-4 flex-shrink-0" />
          <span>{errors._form}</span>
        </p>
      )}

      {/* Submit Execution Button */}
      {!hideSubmit && (
      <div className="pt-2 flex items-center gap-3">
        {fields.length > 0 && workflowId && (
          <button
            type="button"
            onClick={() => {
              const key = storageKeyFor(workflowId, activeEnvironment);
              if (key) {
                try {
                  localStorage.removeItem(key);
                } catch {
                  // ignore
                }
              }
              setValues(buildInitialValues(fields, profiles, activeEnvironment));
              setErrors({});
            }}
            className="inline-flex items-center space-x-1.5 px-3.5 py-3.5 text-xs font-medium text-slate-400 hover:text-slate-200 bg-slate-900 hover:bg-slate-800 border border-slate-800 rounded-xl transition-colors shrink-0"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reset Defaults</span>
          </button>
        )}
        {onScheduleAction && (
          <button
            type="button"
            onClick={() => onScheduleAction(values)}
            disabled={isLoading}
            className="inline-flex items-center space-x-1.5 px-4 py-3.5 text-xs font-semibold text-sky-300 hover:text-white bg-sky-500/10 hover:bg-sky-500/20 border border-sky-500/30 rounded-xl transition-colors shrink-0 disabled:opacity-50"
            title="Schedule this workflow with these inputs"
          >
            <CalendarClock className="h-4 w-4" />
            <span>Schedule...</span>
          </button>
        )}
        <button
          type="submit"
          disabled={isLoading || (isProd && !prodConfirmed)}
          className={`w-full flex items-center justify-center space-x-2 px-6 py-3.5 rounded-xl text-sm font-semibold text-white transition-all transform active:scale-[0.99] disabled:opacity-50 disabled:cursor-not-allowed ${
            isProd
              ? 'bg-gradient-to-r from-rose-600 to-red-700 hover:from-rose-500 hover:to-red-600 shadow-lg shadow-rose-600/30'
              : 'bg-gradient-to-r from-sky-600 to-indigo-600 hover:from-sky-500 hover:to-indigo-500 shadow-lg shadow-sky-600/25'
          }`}
        >
          <Play className="h-4 w-4 fill-white" />
          <span>
            {isLoading
              ? 'Triggering Execution...'
              : isProd
              ? 'Execute in PRODUCTION'
              : `Execute in ${activeEnvironment.toUpperCase()}`}
          </span>
        </button>
      </div>
      )}
    </WrapperTag>
  );
};
