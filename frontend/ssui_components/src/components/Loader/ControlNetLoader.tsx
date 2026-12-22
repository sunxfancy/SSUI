import React from 'react';
import { PersistentComponent } from '../../UIState';
import { registerComponent, ComponentRegister } from '../ComponentsManager';

const names: Record<string, string> = {
    none: '原图', canny: 'Canny', openpose: 'OpenPose · 身体', openpose_full: 'OpenPose · 身体、手、脸',
    depth: 'Depth Anything V2', hed: 'HED · SoftEdge', gray: '灰度', blur: '模糊', invert: '反色',
};

function ControlPreview({ url }: { url: string }) {
    const [src, setSrc] = React.useState('');
    const [error, setError] = React.useState('');
    React.useEffect(() => {
        const controller = new AbortController();
        let objectUrl = '';
        fetch(url, { signal: controller.signal }).then(async response => {
            if (!response.ok) throw new Error((await response.json()).detail);
            const blob = await response.blob();
            if (!controller.signal.aborted) {
                objectUrl = URL.createObjectURL(blob);
                setSrc(objectUrl);
            }
        }).catch(err => {
            if (!controller.signal.aborted) setError(err.message || '控制图生成失败');
        });
        return () => {
            controller.abort();
            if (objectUrl) URL.revokeObjectURL(objectUrl);
        };
    }, [url]);
    if (error) return <span role="alert">{error}</span>;
    return src ? <img style={{ maxWidth: '100%' }} alt="控制图预览" src={src} />
        : <span role="status">正在生成控制图，首次使用可能需要下载模型…</span>;
}

interface ControlNetModel {
    name: string;
    path: string;
}

interface ControlNetLoaderProps {
    script_path: string;
}

const defaults = {
    filePath: '', imagePath: '', weight: 1, vaePath: '',
    begin: 0, end: 1, resize: 'just_resize', mode: 'balanced',
    unionMode: -1, preprocess: 'none', id: 'first',
};
type Guide = typeof defaults;

interface ControlNetLoaderState extends Guide {
    extra: Guide[];
    uploadError: string;
    models: ControlNetModel[];
    vaeModels: ControlNetModel[];
    loading: boolean;
    error: string | null;
}

/**
 * 生成 ControlNet 模型加载器组件。
 *
 * 组件的 onExecute() 返回可供 ss_executor 执行的函数调用描述：
 *   { 'function': 'ssui_image.SD1.SD1ControlNet.load', 'params': { path, image_path, weight } }
 *
 * @param baseType   模型基底类型（sd-1 / sdxl / flux），用于过滤已安装模型
 * @param withVae    FLUX InstantX ControlNet 需要额外的 VAE（用于编码控制图）
 * @param functionName 后端 ControlNet 节点的静态 load 方法
 */
function getControlNetLoader(
    baseType: 'sd-1' | 'sdxl' | 'flux' | 'sd35' | 'qwen',
    withVae: boolean,
    functionName: string,
) {
    const local = baseType === "sd35" || baseType === "qwen";
    return class ControlNetModelLoader extends PersistentComponent<
        ControlNetLoaderProps,
        ControlNetLoaderState
    > {
        protected persistedFields: (keyof ControlNetLoaderState)[] = [
            ...Object.keys(defaults) as (keyof Guide)[], 'extra',
        ];
        state: ControlNetLoaderState = {
            ...defaults, extra: [], uploadError: '',
            models: [],
            vaeModels: [],
            loading: false,
            error: null,
        };

        componentDidMount() {
            super.componentDidMount();
            if (!local) this.fetchModels();
        }

        async fetchModels() {
            this.setState({ loading: true, error: null });
            try {
                const response = await fetch('/api/available_models');
                if (!response.ok) {
                    throw new Error('获取模型列表失败');
                }
                const allModels = await response.json();

                // 已安装的 ControlNet 模型带 "controlnet" 标签（见 server/model_service.py）
                const models = allModels.filter(
                    (model: any) =>
                        String(model.base_model).includes(baseType) &&
                        (model.tags ?? []).includes('controlnet'),
                );
                const vaeModels = withVae
                    ? allModels.filter(
                          (model: any) =>
                              String(model.base_model).includes(baseType) &&
                              (model.tags ?? []).includes('vae'),
                      )
                    : [];

                this.setState({ models, vaeModels, loading: false });
            } catch (error) {
                this.setState({
                    loading: false,
                    error:
                        error instanceof Error
                            ? error.message
                            : '获取模型列表失败',
                });
            }
        }

        update = (id: string, changes: Partial<Guide>) => {
            if (id === defaults.id) this.setState(changes as Pick<ControlNetLoaderState, keyof Guide>);
            else this.setState(({ extra }) => ({
                extra: extra.map(g => g.id === id ? { ...g, ...changes } : g),
            }));
        };

        async upload(id: string, file: File) {
            const data = new FormData();
            data.append('file', file, crypto.randomUUID() + '.' + file.name.split('.').pop());
            this.setState({ uploadError: '' });
            try {
                const query = new URLSearchParams({ script_path: this.props.script_path });
                const res = await fetch('/files/upload?' + query, { method: 'POST', body: data });
                const result = await res.json();
                if (!res.ok || !result.success) throw new Error();
                this.update(id, { imagePath: result.path });
            } catch {
                this.setState({ uploadError: '上传控制图失败，请重新选择图片' });
            }
        }

        onExecute() {
            const controls = [this.state, ...this.state.extra].map(g => {
                validateWindow(g);
                return {
                    path: g.filePath, image_path: g.imagePath, weight: g.weight,
                    begin_step_percent: g.begin, end_step_percent: g.end,
                    resize_mode: g.resize, preprocess: g.preprocess,
                    ...(local ? {} : withVae ? { vae_path: g.vaePath, instantx_control_mode: g.unionMode }
                        : { control_mode: g.mode }),
                };
            });
            if (baseType === "qwen") controls.forEach(c => { c.path = controls[0].path; });
            return controls.length === 1
                ? { function: functionName, params: controls[0] }
                : { function: functionName + '_many', params: { controls } };
        }

        renderModelSelect(
            models: ControlNetModel[],
            value: string,
            placeholder: string,
            onChange: (event: React.ChangeEvent<HTMLSelectElement>) => void,
        ) {
            return (
                <div style={{ marginBottom: '8px' }}>
                    <select
                        value={value}
                        onChange={onChange}
                        style={{ width: '100%' }}
                    >
                        <option value="">{placeholder}</option>
                        {models.map((model, index) => (
                            <option key={index} value={model.path}>
                                {model.name}
                            </option>
                        ))}
                    </select>
                </div>
            );
        }

        renderGuide(g: Guide, index: number) {
            const change = (patch: Partial<Guide>) => this.update(g.id, patch);
            const select = (label: string, key: 'mode' | 'resize' | 'preprocess', values: string[]) => (
                <label>{label}
                    <select value={g[key]} onChange={e => change({ [key]: e.target.value })}>
                        {values.map(v => <option key={v} value={v}>{names[v] ?? v}</option>)}
                    </select>
                </label>
            );
            const slider = (label: string, key: 'begin' | 'end' | 'weight') => (
                <label>{label} {g[key].toFixed(2)}
                    <input style={{ width: '100%' }} type="range" min={key === 'weight' ? -1 : 0}
                        max={key === 'weight' ? 2 : 1} step={0.01} value={g[key]}
                        onChange={e => change({ [key]: Number(e.target.value) })} />
                </label>
            );
            const query = new URLSearchParams({
                path: g.imagePath, preprocess: g.preprocess, script_path: this.props.script_path,
            });
            return <fieldset key={g.id} style={{ display: 'grid', gap: 6, minWidth: 0 }}>
                <legend>ControlNet {index + 1}</legend>
                {local ? (baseType === "qwen" && index > 0 ? <small>共用第一路 Union 模型</small> : <label>{baseType === "qwen" ? "Qwen Union 目录（各路共用）" : "SD3.5 ControlNet 目录"}
                    <input type="text" value={g.filePath} placeholder="本地 Diffusers 目录（含 config.json）"
                        style={{ width: '100%' }} onChange={e => change({ filePath: e.target.value })} />
                </label>) : this.renderModelSelect(this.state.models, g.filePath, '选择控制模型',
                    e => change({ filePath: e.target.value }))}
                {withVae && this.renderModelSelect(this.state.vaeModels, g.vaePath,
                    'InstantX 需要 VAE', e => change({ vaePath: e.target.value }))}
                <input type="file" accept="image/*" style={{ width: '100%' }}
                    onChange={e => {
                        const file = e.target.files?.[0];
                        if (file) void this.upload(g.id, file);
                        e.target.value = '';
                    }} />
                {select('预处理 ', 'preprocess', ['none', 'canny', 'openpose', 'openpose_full', 'depth', 'hed', 'gray', 'blur', 'invert'])}
                {g.imagePath && <ControlPreview key={query.toString()} url={'/api/controlnet/preview?' + query} />}
                {select('缩放 ', 'resize', ['just_resize', 'crop_resize', 'fill_resize', 'just_resize_simple'])}
                {local ? null : withVae ? <label>InstantX Union
                    <select value={g.unionMode} onChange={e => change({ unionMode: Number(e.target.value) })}>
                        {['默认', 'Canny', 'Tile', 'Depth', 'Blur', 'Pose', 'Gray', 'Low quality']
                            .map((v, i) => <option key={v} value={i - 1}>{v}</option>)}
                    </select>
                </label> : select('控制模式 ', 'mode', ['balanced', 'more_prompt', 'more_control', 'unbalanced'])}
                {slider('权重', 'weight')}
                {slider('生效起点', 'begin')}
                {slider('生效终点', 'end')}
                {g.begin >= g.end && <strong role="alert">控制起点必须小于终点</strong>}
                {index > 0 && <button type="button" onClick={() => this.setState(({ extra }) =>
                    ({ extra: extra.filter(item => item.id !== g.id) }))}>移除此路</button>}
            </fieldset>;
        }

        render() {
            if (this.state.loading) return <div>加载中...</div>;
            if (this.state.error) return <div role="alert">{this.state.error}</div>;
            return <div>
                {[this.state, ...this.state.extra].map((g, i) => this.renderGuide(g, i))}
                {this.state.uploadError && <div role="alert">{this.state.uploadError}</div>}
                <button type="button" onClick={() => this.setState(({ extra }) =>
                    ({ extra: [...extra, { ...defaults, id: crypto.randomUUID() }] }))}>
                    + 添加 ControlNet
                </button>
            </div>;
        }
    };
}

// Register into the component manager
[
    {
        name: 'QwenControlNetLoader', type: 'ssui_image.PipelineControl.QwenControlNet', port: 'input',
        component: getControlNetLoader('qwen', false, 'ssui_image.PipelineControl.QwenControlNet.load'),
    } as ComponentRegister,
    {
        name: 'SD35ControlNetLoader', type: 'ssui_image.PipelineControl.SD35ControlNet', port: 'input',
        component: getControlNetLoader('sd35', false, 'ssui_image.PipelineControl.SD35ControlNet.load'),
    } as ComponentRegister,
    {
        'name': 'SD1ControlNetLoader',
        'type': 'ssui_image.SD1.SD1ControlNet',
        'port': 'input',
        'component': getControlNetLoader(
            'sd-1',
            false,
            'ssui_image.SD1.SD1ControlNet.load',
        ),
    } as ComponentRegister,
    {
        'name': 'SDXLControlNetLoader',
        'type': 'ssui_image.SDXL.SDXLControlNet',
        'port': 'input',
        'component': getControlNetLoader(
            'sdxl',
            false,
            'ssui_image.SDXL.SDXLControlNet.load',
        ),
    } as ComponentRegister,
    {
        'name': 'FluxControlNetLoader',
        'type': 'ssui_image.Flux.FluxControlNet',
        'port': 'input',
        'component': getControlNetLoader(
            'flux',
            true,
            'ssui_image.Flux.FluxControlNet.load',
        ),
    } as ComponentRegister,
].forEach(registerComponent);


type WindowSettings = { begin: number; end: number; weight: number };

function validateWindow({ begin, end, weight }: WindowSettings) {
    if (!(begin >= 0 && begin < end && end <= 1 && weight >= -1 && weight <= 2))
        throw new Error('请检查权重和生效区间，起点必须小于终点');
}

function WindowFields({ begin, end, update }: WindowSettings & { update: (a: number, b: number) => void }) {
    return <div style={{ display: 'flex', gap: 8, margin: '8px 0' }}>
        <label>开始 <input type="number" min={0} max={1} step={.05} value={begin}
            onChange={e => update(e.target.valueAsNumber, end)} /></label>
        <label>结束 <input type="number" min={0} max={1} step={.05} value={end}
            onChange={e => update(begin, e.target.valueAsNumber)} /></label>
    </div>;
}

type RefState = WindowSettings & { path: string; encoder: string; image: string; error: string };

function referenceLoader(family: string) {
    return class ReferenceLoader extends PersistentComponent<ControlNetLoaderProps, RefState> {
        protected persistedFields: (keyof RefState)[] = ['path','encoder','image','weight','begin','end'];
        state = { path: '', encoder: '', image: '', weight: .7, begin: 0, end: 1, error: '' };
        onExecute() {
            validateWindow(this.state);
            const { path, encoder, image, weight, begin, end } = this.state;
            return { function: 'ssui_image.' + family + '.' + family + 'IPAdapter.load',
                params: { path: path.trim(), encoder_path: encoder.trim(), image_path: image.trim(),
                    weight, begin_step_percent: begin, end_step_percent: end } };
        }
        async upload(file?: File) {
            if (!file) return;
            const body = new FormData();
            body.append('file', file);
            try {
                const response = await fetch('/files/upload?script_path=' + encodeURIComponent(this.props.script_path), { method: 'POST', body });
                const result = await response.json();
                if (!response.ok || !result.success) throw new Error('参考图上传失败');
                this.setState({ image: result.path, error: '' });
            } catch (err) { this.setState({ error: String(err) }); }
        }
        render() {
            const { path, encoder, image, weight, error } = this.state;
            return <div style={{ display: 'grid', gap: 6 }}>
                <label>{family === 'Flux' ? 'XLabs' : family} IP-Adapter
                    <input style={{ width: '100%' }} placeholder="适配器 .safetensors" value={path}
                        onChange={e => this.setState({ path: e.target.value })} /></label>
                <label>CLIP Vision<input style={{ width: '100%' }} placeholder="图像编码器目录" value={encoder}
                    onChange={e => this.setState({ encoder: e.target.value })} /></label>
                <label>参考图<input value={image} placeholder="本地图片路径" style={{ width: '100%' }}
                    onChange={e => this.setState({ image: e.target.value })} /></label>
                <input type="file" accept="image/*" onChange={e => this.upload(e.target.files?.[0])} />
                {error && <div role="alert">{error}</div>}
                {image && <img src={'/file?path=' + encodeURIComponent(image)} alt="参考图" style={{maxWidth:'100%',maxHeight:180}} />}
                <label>参考权重 {weight.toFixed(2)}<input style={{width:'100%'}} type="range" min={0} max={2}
                    step={.05} value={weight} onChange={e => this.setState({weight:e.target.valueAsNumber})} /></label>
                <WindowFields {...this.state} update={(begin,end) => this.setState({begin,end})} />
            </div>;
        }
    };
}

for (const family of ['SD1','SDXL','Flux']) {
    registerComponent({ name: family + 'IPAdapterLoader', type: 'ssui_image.' + family + '.' + family + 'IPAdapter',
        port: 'input', component: referenceLoader(family) } as ComponentRegister);
}
