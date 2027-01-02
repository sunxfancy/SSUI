import type { Meta, StoryObj } from '@storybook/react';
import { ResourceMonitor } from './ResourceMonitor';

const gib = 2 ** 30;
const ram = { total: 16 * gib, used: 10 * gib, available: 6 * gib };
const routes = {
    'GET /api/resources/': { ram, gpus: [{ index: 0, name: 'Demo GPU', total: 8 * gib, used: 3 * gib, available: 5 * gib }], gpu_error: null },
    'GET /api/resources/disk-requests': [],
};
const meta = {
    title: 'Functional UI/Resource Monitor', component: ResourceMonitor,
    parameters: { offline: { routes } },
} satisfies Meta<typeof ResourceMonitor>;
export default meta;
type Story = StoryObj<typeof meta>;
export const WithGpu: Story = {};
export const SharedMemory: Story = {
    parameters: { offline: { routes: { 'GET /api/resources/': { ram, gpus: [], gpu_error: null } } } },
};

const request = { id: 'demo', model: 'Demo SDXL', required_bytes: 8 * gib };
let pending = true;
export const DiskOffloadRequest: Story = {
    loaders: [() => { pending = true; return {}; }],
    parameters: { offline: { routes: {
        'GET /api/resources/disk-requests': () => pending ? [request] : [],
        'POST /api/resources/disk-requests/demo': () => { pending = false; return {}; },
    } } },
};
