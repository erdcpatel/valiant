import { InputFieldSchema, WorkflowSchema } from '../../types';

export type CadenceMode = 'daily' | 'interval' | 'weekly' | 'custom';

export interface SimpleCadenceConfig {
  mode: CadenceMode;
  timeHHMM: string; // Local time "HH:MM" (24h)
  intervalCron: string; // e.g. "*/15 * * * *"
  weekdays: number[]; // JS-style 0=Sun..6=Sat
  customCron: string;
}

export const INTERVAL_PRESETS = [
  { label: 'Every 5m', cron: '*/5 * * * *' },
  { label: 'Every 15m', cron: '*/15 * * * *' },
  { label: 'Every 30m', cron: '*/30 * * * *' },
  { label: 'Every 1h', cron: '0 * * * *' },
  { label: 'Every 2h', cron: '0 */2 * * *' },
  { label: 'Every 6h', cron: '0 */6 * * *' },
  { label: 'Every 12h', cron: '0 */12 * * *' },
] as const;

export const WEEKDAY_OPTIONS = [
  { value: 1, label: 'Mon' },
  { value: 2, label: 'Tue' },
  { value: 3, label: 'Wed' },
  { value: 4, label: 'Thu' },
  { value: 5, label: 'Fri' },
  { value: 6, label: 'Sat' },
  { value: 0, label: 'Sun' },
] as const;

/**
 * Convert local HH:MM (and optional weekdays) to a 5-field UTC cron expression
 * since ValiantFlow's AsyncScheduler evaluates cron expressions in UTC.
 *
 * @param utcOffsetMinutes Matches `new Date().getTimezoneOffset()` (minutes to add to local time to get UTC; e.g. IST +05:30 -> -330).
 */
export function buildCronFromSimpleCadence(
  config: SimpleCadenceConfig,
  utcOffsetMinutes: number = new Date().getTimezoneOffset()
): string {
  if (config.mode === 'custom') {
    return config.customCron.trim() || '0 * * * *';
  }
  if (config.mode === 'interval') {
    return config.intervalCron || '*/15 * * * *';
  }

  const [rawH, rawM] = (config.timeHHMM || '09:00').split(':');
  const localH = Math.min(23, Math.max(0, Number.parseInt(rawH || '9', 10) || 0));
  const localM = Math.min(59, Math.max(0, Number.parseInt(rawM || '0', 10) || 0));

  const totalLocalMinutes = localH * 60 + localM;
  const shiftedMinutes = totalLocalMinutes + utcOffsetMinutes;
  const dayShift = Math.floor(shiftedMinutes / 1440);
  const utcMinutes = ((shiftedMinutes % 1440) + 1440) % 1440;
  const utcH = Math.floor(utcMinutes / 60);
  const utcM = utcMinutes % 60;

  if (config.mode === 'daily') {
    return `${utcM} ${utcH} * * *`;
  }

  // Weekly mode: shift selected weekdays if local->UTC crossed midnight
  const selectedDays = config.weekdays.length > 0 ? config.weekdays : [1, 2, 3, 4, 5];
  const shiftedDays = Array.from(
    new Set(selectedDays.map((d) => (((d + dayShift) % 7) + 7) % 7))
  ).sort((a, b) => a - b);

  return `${utcM} ${utcH} * * ${shiftedDays.join(',')}`;
}

export function suggestScheduleName(workflowName: string, mode: CadenceMode): string {
  if (!workflowName) return '';
  const prefix =
    mode === 'daily'
      ? 'Daily'
      : mode === 'weekly'
      ? 'Weekly'
      : mode === 'interval'
      ? 'Periodic'
      : 'Scheduled';
  return `${prefix} — ${workflowName}`;
}

/**
 * Reverse-parse a stored 5-field UTC cron expression back into SimpleCadenceConfig
 * for Edit Schedule mode. Falls back cleanly to `custom` for complex expressions.
 */
export function parseCronToSimpleCadence(
  cron: string,
  utcOffsetMinutes: number = new Date().getTimezoneOffset()
): SimpleCadenceConfig {
  const trimmed = (cron || '').trim();
  const base: SimpleCadenceConfig = {
    mode: 'custom',
    timeHHMM: '09:00',
    intervalCron: '*/15 * * * *',
    weekdays: [1, 2, 3, 4, 5],
    customCron: trimmed || '0 9 * * *',
  };

  if (INTERVAL_PRESETS.some((p) => p.cron === trimmed)) {
    return { ...base, mode: 'interval', intervalCron: trimmed };
  }

  const parts = trimmed.split(/\s+/);
  if (parts.length !== 5) return base;
  const [minStr, hourStr, dom, mon, dow] = parts;
  if (dom !== '*' || mon !== '*') return base;
  if (!/^\d+$/.test(minStr) || !/^\d+$/.test(hourStr)) return base;

  const utcM = Number.parseInt(minStr, 10);
  const utcH = Number.parseInt(hourStr, 10);
  if (utcM < 0 || utcM > 59 || utcH < 0 || utcH > 23) return base;

  const totalUtcMinutes = utcH * 60 + utcM;
  const shiftedMinutes = totalUtcMinutes - utcOffsetMinutes;
  const localDayShift = Math.floor(shiftedMinutes / 1440);
  const localMinutes = ((shiftedMinutes % 1440) + 1440) % 1440;
  const localH = Math.floor(localMinutes / 60);
  const localM = localMinutes % 60;
  const timeHHMM = `${String(localH).padStart(2, '0')}:${String(localM).padStart(2, '0')}`;

  if (dow === '*') {
    return { ...base, mode: 'daily', timeHHMM };
  }

  if (/^[0-7](,[0-7])*$/.test(dow)) {
    const weekdays = Array.from(
      new Set(
        dow
          .split(',')
          .map((token) => Number.parseInt(token, 10) % 7)
          .map((d) => (((d + localDayShift) % 7) + 7) % 7)
      )
    ).sort((a, b) => a - b);
    return { ...base, mode: 'weekly', timeHHMM, weekdays };
  }

  return base;
}

/**
 * Strip masked placeholder secrets ("********") when pre-filling a schedule from a past run
 * so literal mask strings are never persisted into a schedule's inputs.
 */
export function sanitizeInputsForSchedule(
  inputs: Record<string, any> | undefined,
  workflow?: WorkflowSchema
): { cleanedInputs: Record<string, any>; strippedKeys: string[] } {
  const cleanedInputs: Record<string, any> = {};
  const strippedKeys: string[] = [];
  const fieldByName = new Map<string, InputFieldSchema>(
    (workflow?.inputs || []).map((f) => [f.name, f])
  );

  Object.entries(inputs || {}).forEach(([k, v]) => {
    const field = fieldByName.get(k);
    const isSecretField =
      field?.type === 'password' ||
      Boolean(field?.sensitive) ||
      /password|secret|token|key/i.test(k);

    if (v === '********' || (isSecretField && typeof v === 'string' && /^\*+$/.test(v))) {
      strippedKeys.push(k);
      return;
    }
    cleanedInputs[k] = v;
  });

  return { cleanedInputs, strippedKeys };
}

export function buildScheduleInitialInputs(
  workflow?: WorkflowSchema,
  prefillInputs?: Record<string, any>
): Record<string, any> {
  const result: Record<string, any> = {};
  (workflow?.inputs || []).forEach((f) => {
    if (f.default !== undefined && f.default !== null) {
      result[f.name] = f.default;
    } else if (f.type === 'boolean') {
      result[f.name] = false;
    } else {
      result[f.name] = '';
    }
  });
  Object.entries(prefillInputs || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null) {
      result[k] = v;
    }
  });
  return result;
}
