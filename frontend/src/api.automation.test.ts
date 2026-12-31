import { afterEach, describe, expect, it, vi } from 'vitest';
import { deleteWebhook, runScheduleNow, testWebhookPing } from './api';

describe('automation API client contracts', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('runScheduleNow returns top-level run_id when backend omits data wrapper', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          success: true,
          run_id: 'run_20261231_090500_abc123',
          message: "Successfully triggered schedule 'Daily Sync'",
          environment: 'dev',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    );

    const res = await runScheduleNow('sched/1');

    expect(fetchSpy).toHaveBeenCalledWith(
      '/api/schedules/sched%2F1/run',
      expect.objectContaining({ method: 'POST', credentials: 'include' })
    );
    expect(res.run_id).toBe('run_20261231_090500_abc123');
    expect(res.success).toBe(true);
  });

  it('testWebhookPing calls /webhooks/config/:id/test and returns top-level run_id', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          success: true,
          run_id: 'run_20261231_090510_def456',
          message: "Test ping dispatched for webhook 'GitHub Hook'",
          environment: 'dev',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    );

    const res = await testWebhookPing('hook-1');

    expect(fetchSpy).toHaveBeenCalledWith(
      '/api/webhooks/config/hook-1/test',
      expect.objectContaining({ method: 'POST', credentials: 'include' })
    );
    expect(res.run_id).toBe('run_20261231_090510_def456');
    expect(res.success).toBe(true);
  });

  it('deleteWebhook calls /webhooks/config/:id with DELETE', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ success: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    );

    await deleteWebhook('hook-1');

    expect(fetchSpy).toHaveBeenCalledWith(
      '/api/webhooks/config/hook-1',
      expect.objectContaining({ method: 'DELETE', credentials: 'include' })
    );
  });
});
