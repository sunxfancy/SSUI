import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import '../src/components/InternalComponents';
import { getComponent } from '../src/components/ComponentsManager';
import { loraParams, LoraFields } from '../src/components/Loader/LoraFields';

function loader(name: string) {
    const registered = getComponent(name);
    expect(registered).toBeDefined();
    return new registered!.component({});
}

describe('LoRA model panels', () => {
    it.each(['LTXAdaptersLoader', 'WanVideoModelLoader', 'Wan2T2VModelLoader', 'Wan2I2VModelLoader',
        'Wan21T2V13BModelLoader', 'Wan22TI2VModelLoader', 'CogVideoModelLoader',
        'HunyuanVideoModelLoader', 'HunyuanImageToVideoModelLoader', 'AnimateDiffModelLoader',
        'Wan21ModelLoader', 'CogVideo2BModelLoader', 'QwenImageModelLoader', 'Flux2KleinModelLoader'])
    ('sends optional adapter settings for %s', name => {
        const panel = loader(name);
        panel.state = { ...panel.state, values: { model_path: 'models/base' },
            loraPath: 'models/adapter.safetensors', loraWeight: -0.5 };
        expect(panel.onExecute().params).toMatchObject({ lora_path: 'models/adapter.safetensors', lora_weight: -0.5 });
        expect(panel.persistedFields).toEqual(expect.arrayContaining(['loraPath', 'loraWeight']));
    });

    it.each(['Wan22T2VA14BModelLoader', 'Wan22I2VA14BModelLoader'])
    ('keeps high and low noise adapters separate for %s', name => {
        const panel = loader(name);
        panel.state = { ...panel.state, loraPath: 'high.safetensors', loraWeight: 0.3,
            lowPath: 'low.safetensors', lowWeight: 0.7 };
        expect(panel.onExecute().params).toEqual({ high_noise_lora_path: 'high.safetensors',
            high_noise_lora_weight: 0.3, low_noise_lora_path: 'low.safetensors', low_noise_lora_weight: 0.7 });
        expect(renderToStaticMarkup(panel.render())).toContain('双专家模型库');
        expect(renderToStaticMarkup(panel.render())).toContain('高噪声 LoRA');
        expect(renderToStaticMarkup(panel.render())).toContain('低噪声 LoRA');
    });

    it('rejects invalid weights and renders optional file controls', () => {
        expect(() => loraParams('', NaN)).toThrow('LoRA');
        expect(loraParams('  ', 1)).toEqual({ lora_path: '', lora_weight: 1 });
        const html = renderToStaticMarkup(React.createElement(LoraFields, {
            path: 'adapter.safetensors', weight: 0.8, onPath: () => {}, onWeight: () => {} }));
        expect(html).toContain('adapter.safetensors');
        expect(html).toContain('LoRA 权重');
    });
});

it('persists stacks and sends only enabled nonzero adapters', () => {
    const panel = loader('Wan22T2VA14BModelLoader');
    panel.state = { ...panel.state, loraPath: 'a', loraWeight: -0.5, extras: [
        { path: 'skip', weight: 1, enabled: false }, { path: ' b ', weight: 0.25, enabled: true }
    ], lowPath: 'low', lowWeight: 1 };
    expect(panel.onExecute().params).toEqual({ high_noise_lora_path: ['a','b'],
        high_noise_lora_weight: [-0.5,0.25], low_noise_lora_path: 'low', low_noise_lora_weight: 1 });
    expect(panel.persistedFields).toContain('extras');
    expect(renderToStaticMarkup(panel.render())).toContain('skip');
});

it.each(['SD1ModelLoader', 'SDXLModelLoader', 'FluxModelLoader', 'Flux2KleinModelLoader',
    'QwenImageModelLoader', '文本模型'])('passes stacks through %s', name => {
    const panel = loader(name);
    panel.state = { ...panel.state, modelPath: 'base', loraPath: 'a', weight: 1, loraWeight: 1,
        extras: [{ path: 'b', weight: -0.2, enabled: true }] };
    expect(panel.onExecute().params).toMatchObject({ lora_path: ['a', 'b'], lora_weight: [1, -0.2] });
    panel.state.disabled = true;
    expect(panel.onExecute().params).toMatchObject({ lora_path: 'b', lora_weight: -0.2 });
    expect(panel.persistedFields).toEqual(expect.arrayContaining(['extras', 'disabled']));
});

it('offers only compatible installed adapters with descriptions', () => {
    const html = renderToStaticMarkup(React.createElement(LoraFields, {
        path: 'a', weight: 1, onPath: () => {}, onWeight: () => {}, family: 'sdxl',
        models: [
            { name: 'correct', path: 'a', tags: ['lora'], base_model: 'sdxl', description: 'trigger words' },
            { name: 'wrong', path: 'b', tags: ['lora'], base_model: 'sd-1' },
            { name: 'wrong', path: 'c', tags: ['main'], base_model: 'sdxl' }
        ]
    }));
    expect(html).toContain('correct');
    expect(html).toContain('trigger words');
    expect(html).not.toContain('wrong');
});

it('validates and persists LoRA training options', () => {
    const panel = loader('LoraTrainingLoader');
    expect(() => panel.onExecute()).toThrow();
    Object.assign(panel.state, { directory: 'samples', trigger: 'coral', name: 'reef', steps: 10 });
    expect(panel.onExecute()).toMatchObject({ function: 'ssui_image.Training.Training.load',
        params: { directory: 'samples', trigger: 'coral', name: 'reef', steps: 10 } });
    expect(panel.persistedFields).toContain('rank');
    panel.state.lr = NaN;
    expect(() => panel.onExecute()).toThrow();
});
