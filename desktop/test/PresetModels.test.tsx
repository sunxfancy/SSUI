import React from 'react';
import { BlueprintProvider } from '@blueprintjs/core';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import PresetModels from '../src/components/ModelAdding/PresetModels';
import TaskService from '../src/services/TaskService';

vi.mock('../src/services/apiBase', () => ({ getApiBaseUrl: () => '' }));

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it('submits one preset with its route and renders the local file inventory', async () => {
    const tasks = TaskService.getInstance();
    vi.spyOn(tasks, 'fetchTasks').mockResolvedValue([]);
    vi.spyOn(tasks, 'subscribe').mockReturnValue(() => {});
    const create = vi.spyOn(tasks, 'createDownloadTask').mockResolvedValue('task');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({
        directory: '/shared/presets',
        items: [{ id: 'example', name: 'Sample', fileCount: 2, localCount: 1,
                  models: [{ name: 'Main' }, { name: 'Encoder' }] }]
    }) }));
    render(<BlueprintProvider><PresetModels /></BlueprintProvider>);
    expect(await screen.findByText('/shared/presets')).toBeVisible();
    expect(screen.getByText(/1\/2 files/)).toBeVisible();
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'cn' } });
    fireEvent.click(screen.getByRole('button', { name: /download/i }));
    await waitFor(() => expect(create).toHaveBeenCalledWith('preset:cn', 'Sample', undefined, 'example'));
    expect(create).toHaveBeenCalledTimes(1);
});

it('shows measured throughput and lets the user prefer the recommended host', async () => {
    const tasks = TaskService.getInstance();
    vi.spyOn(tasks, 'fetchTasks').mockResolvedValue([]);
    vi.spyOn(tasks, 'subscribe').mockReturnValue(() => {});
    const fetch = vi.fn()
        .mockResolvedValueOnce({ ok: true, json: async () => ({ items: [] }) })
        .mockResolvedValueOnce({ ok: true, json: async () => ({ items: [
            { host: 'modelscope.cn', mbps: 25, latency: 230 },
            { host: 'hf-mirror.com', mbps: null, latency: null }
        ] }) });
    vi.stubGlobal('fetch', fetch);
    render(<BlueprintProvider><PresetModels /></BlueprintProvider>);
    fireEvent.click(await screen.findByRole('button', { name: /speed test/i }));
    expect(await screen.findByText('25 MB/s')).toBeVisible();
    expect(screen.getByText('Unavailable')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: /recommended/i }));
    expect(screen.getByRole('combobox')).toHaveValue('modelscope.cn');
    expect(fetch).toHaveBeenLastCalledWith('/api/preset_models/speed-test', { method: 'POST' });
});
