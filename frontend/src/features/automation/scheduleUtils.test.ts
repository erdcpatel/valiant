import { describe, expect, it } from 'vitest';
import {
  buildCronFromSimpleCadence,
  buildScheduleInitialInputs,
  parseCronToSimpleCadence,
  sanitizeInputsForSchedule,
  suggestScheduleName,
} from './scheduleUtils';
import { WorkflowSchema } from '../../types';

describe('scheduleUtils', () => {
  it('converts local daily time to UTC cron accurately', () => {
    // UTC (offset 0)
    expect(
      buildCronFromSimpleCadence(
        { mode: 'daily', timeHHMM: '09:00', intervalCron: '', weekdays: [], customCron: '' },
        0
      )
    ).toBe('0 9 * * *');

    // IST (+05:30 -> getTimezoneOffset() = -330)
    expect(
      buildCronFromSimpleCadence(
        { mode: 'daily', timeHHMM: '09:00', intervalCron: '', weekdays: [], customCron: '' },
        -330
      )
    ).toBe('30 3 * * *');

    // PDT (-07:00 -> getTimezoneOffset() = 420)
    expect(
      buildCronFromSimpleCadence(
        { mode: 'daily', timeHHMM: '09:00', intervalCron: '', weekdays: [], customCron: '' },
        420
      )
    ).toBe('0 16 * * *');
  });

  it('shifts weekly weekdays when local-to-UTC crosses midnight', () => {
    // 01:00 IST (Monday=1) -> 19:30 UTC previous day (Sunday=0)
    expect(
      buildCronFromSimpleCadence(
        { mode: 'weekly', timeHHMM: '01:00', intervalCron: '', weekdays: [1], customCron: '' },
        -330
      )
    ).toBe('30 19 * * 0');
  });

  it('strips masked secrets when pre-filling from a past run', () => {
    const wf = {
      id: 'portal_sync',
      name: 'portal_sync',
      description: 'sync',
      version: '1.0.0',
      tags: [],
      inputs: [
        { name: 'env_url', label: 'URL', type: 'text', required: true, default: 'https://a.com' },
        { name: 'api_password', label: 'Password', type: 'password', required: false },
        { name: 'max_rows', label: 'Max Rows', type: 'number', required: false, default: 50 },
      ],
      steps: [],
    } as unknown as WorkflowSchema;

    const { cleanedInputs, strippedKeys } = sanitizeInputsForSchedule(
      { env_url: 'https://prod.corp', api_password: '********', token: '********' },
      wf
    );

    expect(strippedKeys).toEqual(['api_password', 'token']);
    expect(cleanedInputs).toEqual({ env_url: 'https://prod.corp' });

    const merged = buildScheduleInitialInputs(wf, cleanedInputs);
    expect(merged).toEqual({
      env_url: 'https://prod.corp',
      api_password: '',
      max_rows: 50,
    });
  });

  it('suggests readable schedule names by cadence mode', () => {
    expect(suggestScheduleName('daily_recon', 'daily')).toBe('Daily — daily_recon');
    expect(suggestScheduleName('daily_recon', 'weekly')).toBe('Weekly — daily_recon');
    expect(suggestScheduleName('daily_recon', 'interval')).toBe('Periodic — daily_recon');
  });

  it('reverse-parses UTC cron expressions back into simple cadence configs', () => {
    // Daily 30 3 * * * in IST (-330) -> 09:00 local
    expect(parseCronToSimpleCadence('30 3 * * *', -330)).toMatchObject({
      mode: 'daily',
      timeHHMM: '09:00',
    });

    // Weekly 30 19 * * 0 in IST (-330) -> 01:00 local Monday (1)
    expect(parseCronToSimpleCadence('30 19 * * 0', -330)).toMatchObject({
      mode: 'weekly',
      timeHHMM: '01:00',
      weekdays: [1],
    });

    // Interval preset
    expect(parseCronToSimpleCadence('*/15 * * * *', 0)).toMatchObject({
      mode: 'interval',
      intervalCron: '*/15 * * * *',
    });

    // Complex cron falls back to custom
    expect(parseCronToSimpleCadence('0 9 1 * *', 0)).toMatchObject({
      mode: 'custom',
      customCron: '0 9 1 * *',
    });
  });
});
