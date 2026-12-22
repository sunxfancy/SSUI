import { getComponentsByType } from '../src/components/ComponentsManager';

// 触发 ControlNetLoader 模块内的组件注册
import '../src/components/Loader/ControlNetLoader';

describe('ControlNetLoader', () => {
    it('registers loaders for SD1.5 / SDXL / FLUX ControlNet types', () => {
        const sd1 = getComponentsByType('ssui_image.SD1.SD1ControlNet');
        const sdxl = getComponentsByType('ssui_image.SDXL.SDXLControlNet');
        const flux = getComponentsByType('ssui_image.Flux.FluxControlNet');

        expect(sd1.some((c) => c.name === 'SD1ControlNetLoader')).toBe(true);
        expect(sdxl.some((c) => c.name === 'SDXLControlNetLoader')).toBe(true);
        expect(flux.some((c) => c.name === 'FluxControlNetLoader')).toBe(true);
    });

    it('emits a load() call description consumable by ss_executor', () => {
        const registered = getComponentsByType(
            'ssui_image.SD1.SD1ControlNet',
        ).find((c) => c.name === 'SD1ControlNetLoader');
        expect(registered).toBeDefined();

        // 通过 createComponent 拿到一个实例，验证 onExecute 的输出结构
        const element = registered!.createComponent(
            { current: null } as never,
            {
                name: 'control',
                type: 'ssui_image.SD1.SD1ControlNet',
                port: 'input',
                root_path: '',
                script_path: 'examples/basic/workflow-sd1.py',
            },
        );

        // createComponent 返回 React 元素；直接实例化组件类来验证 onExecute
        const Cls = registered!.component as new (props: {
            script_path: string;
        }) => { onExecute(): any };
        const instance = new Cls({ script_path: 'examples/basic/workflow-sd1.py' });
        const result = instance.onExecute();

        expect(result.function).toBe('ssui_image.SD1.SD1ControlNet.load');
        expect(result.params).toHaveProperty('path');
        expect(result.params).toHaveProperty('image_path');
        expect(result.params).toHaveProperty('weight', 1.0);
        expect(element).toBeDefined();
    });
});

it('serializes independent FLUX guides and rejects an empty interval', () => {
    const loader = getComponentsByType('ssui_image.Flux.FluxControlNet')
        .find(c => c.name === 'FluxControlNetLoader')!;
    const Component = loader.component as any;
    const instance = new Component({ script_path: 'workflow.py' });
    const second = { ...instance.state, id: 'b', filePath: 'union', imagePath: 'b.png',
        vaePath: 'vae', begin: .2, end: .7, weight: .4, unionMode: 4, preprocess: 'gray' };
    instance.state.extra = [second];
    const { function: method, params } = instance.onExecute();
    expect(method).toBe('ssui_image.Flux.FluxControlNet.load_many');
    expect(params.controls).toHaveLength(2);
    expect(params.controls[0].instantx_control_mode).toBe(-1);
    expect(params.controls[1]).toMatchObject({
        path: 'union', image_path: 'b.png', vae_path: 'vae', weight: .4,
        instantx_control_mode: 4, begin_step_percent: .2, end_step_percent: .7, preprocess: 'gray',
    });
    second.begin = .7;
    expect(() => instance.onExecute()).toThrow();
});

it.each(['SD35', 'Qwen'])('uses local Diffusers paths for %s without SD-specific modes', family => {
    const type = 'ssui_image.PipelineControl.' + family + 'ControlNet';
    const Loader = getComponentsByType(type)[0].component as any;
    const instance = new Loader({ script_path: 'workflow-controlnet.py' });
    instance.state.filePath = 'models/local';
    instance.state.preprocess = 'depth';
    const result = instance.onExecute();
    expect(result.function).toBe(type + '.load');
    expect(result.params).toMatchObject({ path: 'models/local', preprocess: 'depth' });
    expect(result.params).not.toHaveProperty('control_mode');
    expect(result.params).not.toHaveProperty('instantx_control_mode');
});

it.each(['SD1','SDXL','Flux'])('sends %s control preprocessing and step range', family => {
    const C = getComponentsByType('ssui_image.' + family + '.' + family + 'ControlNet')[0].component as any;
    const panel = new C({});
    Object.assign(panel.state, { begin: 0.2, end: 0.8, preprocess: 'canny', resize: 'crop_resize', mode: 'more_control', unionMode: 2 });
    expect(panel.onExecute().params).toMatchObject({ begin_step_percent: .2, end_step_percent: .8, preprocess: 'canny' });
    expect(panel.onExecute().params).toMatchObject({ resize_mode: 'crop_resize',
        ...(family === 'Flux' ? { instantx_control_mode: 2 } : { control_mode: 'more_control' }) });
    panel.state.begin = .9;
    expect(() => panel.onExecute()).toThrow();
});

it.each(['SD1','SDXL','Flux'])('registers %s reference inputs', family => {
    const C = getComponentsByType('ssui_image.' + family + '.' + family + 'IPAdapter')[0].component as any;
    const panel = new C({});
    Object.assign(panel.state, { path: 'ip.safetensors', encoder: 'clip', weight: .4 });
    expect(panel.onExecute().params).toMatchObject({ path: 'ip.safetensors', encoder_path: 'clip', weight: .4 });
});
