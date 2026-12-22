import type { Meta, StoryObj } from '@storybook/react';
import { within } from '@testing-library/dom';
import { Studio } from '../ImageStudio';
import { sampleImage } from '../../../.storybook/mocks/fixtures';

const base = '/mock/models/demo.safetensors';
const adapter = '/mock/models/watercolor.safetensors';
const routes = {
  'GET /api/available_models': [
    { path: base, name: 'Demo SD1', base_model: 'sd-1', tags: ['checkpoint'] },
    { path: adapter, name: 'Watercolor', base_model: 'sd-1', tags: ['lora'] },
  ],
  'GET /api/adapter-info': ({ url }: { url: URL }) =>
    url.searchParams.get('path') === adapter ? { triggers: ['watercolor'], rank: '8', preview: sampleImage } : {},
  'POST /api/studio/edges': sampleImage,
  'POST /api/studio/jobs': 'generation-demo',
  'GET /api/studio/jobs/generation-demo': { phase: 'done', preview: sampleImage, path: '/mock/result.png' },
};

const meta = {
  title: 'Desktop/Image Studio',
  component: Studio,
  parameters: { layout: 'fullscreen', offline: { routes } },
  argTypes: { acquire: { action: 'acquire' }, generate: { action: 'generate' }, openFile: { action: 'openFile' } },
} satisfies Meta<typeof Studio>;
export default meta;
type Story = StoryObj<typeof Studio>;

export const Generation: Story = {};
export const WithLora: Story = { args: { preset: { base, family: 'SD1', path: adapter, trigger: 'watercolor' } } };
export const Training: Story = {
  args: { training: true },
  parameters: { offline: { routes: {
    'POST /api/studio/jobs': 'training-demo',
    'GET /api/studio/jobs/training-demo': {
      phase: 'done', step: 100, losses: [0.91, 0.54, 0.32], memory: 3840, eta: 0,
      checkpoints: [adapter], resumeSteps: [50], preview: sampleImage, path: adapter,
    },
  } } },
};

export const ModelLibrary: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    canvas.getByRole('button', { name: '模型库' }).click();
    await canvas.findByRole('button', { name: '+ watercolor' });
  },
};
