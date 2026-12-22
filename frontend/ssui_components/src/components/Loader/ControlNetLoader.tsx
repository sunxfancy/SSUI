import React from 'react';
import { PersistentComponent } from '../../UIState';
import { registerComponent, ComponentRegister } from '../ComponentsManager';

interface ControlNetModel {
    name: string;
    path: string;
}

interface ControlNetLoaderProps {
    script_path: string;
}

interface ControlNetLoaderState {
    filePath: string;
    imagePath: string;
    weight: number;
    begin: number;
    end: number;
    preprocess: string;
    resize: string;
    mode: string;
    unionMode: number;
    vaePath: string;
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
    baseType: 'sd-1' | 'sdxl' | 'flux',
    withVae: boolean,
    functionName: string,
) {
    return class ControlNetModelLoader extends PersistentComponent<
        ControlNetLoaderProps,
        ControlNetLoaderState
    > {
        protected persistedFields: (keyof ControlNetLoaderState)[] = ['filePath', 'imagePath', 'weight', 'vaePath', 'begin', 'end', 'preprocess', 'resize', 'mode', 'unionMode'];
        state: ControlNetLoaderState = {
            filePath: '',
            imagePath: '',
            weight: 1.0,
            begin: 0, end: 1, preprocess: 'none', resize: 'just_resize', mode: 'balanced', unionMode: -1,
            vaePath: '',
            models: [],
            vaeModels: [],
            loading: false,
            error: null,
        };

        componentDidMount() {
            super.componentDidMount();
            this.fetchModels();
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

        handleImageChange = async (
            event: React.ChangeEvent<HTMLInputElement>,
        ) => {
            const file = event.target.files?.[0];
            if (!file) return;

            const formData = new FormData();
            formData.append('file', file);
            try {
                const response = await fetch(
                    `/files/upload?script_path=${encodeURIComponent(this.props.script_path)}`,
                    { method: 'POST', body: formData },
                );
                const data = await response.json();
                if (data.success) {
                    this.setState({ imagePath: data.path });
                }
            } catch (error) {
                console.error('上传控制图失败:', error);
            }
        };

        onExecute() {
            validateWindow(this.state);
            const params: any = {
                begin_step_percent: this.state.begin, end_step_percent: this.state.end,
                preprocess: this.state.preprocess,
                resize_mode: this.state.resize,
                ...(withVae ? { instantx_control_mode: this.state.unionMode } : { control_mode: this.state.mode }),
                path: this.state.filePath,
                image_path: this.state.imagePath,
                weight: this.state.weight,
            };
            if (withVae) {
                params.vae_path = this.state.vaePath;
            }
            return { 'function': functionName, 'params': params };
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

        render() {
            const { models, vaeModels, loading, error } = this.state;
            if (loading) {
                return <div>加载中...</div>;
            }
            if (error) {
                return <div style={{ color: 'red' }}>{error}</div>;
            }

            return (
                <div>
                    {this.renderModelSelect(
                        models,
                        this.state.filePath,
                        '选择 ControlNet 模型...',
                        (event) =>
                            this.setState({ filePath: event.target.value }),
                    )}
                    <input aria-label="ControlNet 路径" style={{ width: '100%' }}
                        placeholder="权重文件或 Diffusers 目录" value={this.state.filePath}
                        onChange={e => this.setState({ filePath: e.target.value })} />
                    <label>预处理 <select value={this.state.preprocess} onChange={e => this.setState({ preprocess: e.target.value })}>
                        <option value="none">原始控制图</option><option value="canny">Canny 边缘</option>
                    </select></label>
                    <label>尺寸匹配 <select value={this.state.resize} onChange={e => this.setState({resize: e.target.value})}>
                        <option value="just_resize">缩放</option>
                        <option value="crop_resize">居中裁剪</option>
                        <option value="fill_resize">等比填充</option>
                        <option value="just_resize_simple">简单缩放</option>
                    </select></label>
                    {withVae ? <label>InstantX 模式编号（-1 关闭）
                        <input type="number" min={-1} step={1} value={this.state.unionMode}
                            onChange={e => this.setState({unionMode: e.target.valueAsNumber})} /></label> :
                        <label>控制模式 <select value={this.state.mode} onChange={e => this.setState({mode: e.target.value})}>
                            <option value="balanced">均衡</option>
                            <option value="more_prompt">提示词优先</option>
                            <option value="more_control">控制图优先</option>
                            <option value="unbalanced">仅正向控制</option>
                        </select></label>}
                    <WindowFields {...this.state} update={(begin,end) => this.setState({begin,end})} />
                    {withVae &&
                        this.renderModelSelect(
                            vaeModels,
                            this.state.vaePath,
                            '选择 ControlNet VAE（可选）...',
                            (event) =>
                                this.setState({ vaePath: event.target.value }),
                        )}
                    {withVae && <input style={{width:'100%'}} placeholder="InstantX VAE 路径" value={this.state.vaePath}
                        onChange={e => this.setState({vaePath:e.target.value})} />}
                    <input style={{width:'100%'}} placeholder="控制图片路径" value={this.state.imagePath}
                        onChange={e => this.setState({imagePath:e.target.value})} />
                    <div style={{ marginBottom: '8px' }}>
                        <input
                            type="file"
                            accept="image/*"
                            onChange={this.handleImageChange}
                            style={{ width: '100%' }}
                        />
                    </div>
                    {this.state.imagePath && (
                        <div style={{ marginBottom: '8px' }}>
                            <img
                                src={'/file?path=' + encodeURIComponent(this.state.imagePath)}
                                alt="control image preview"
                                style={{ maxWidth: '100%', height: 'auto' }}
                            />
                        </div>
                    )}
                    <div style={{ marginBottom: '8px' }}>
                        <label>
                            权重: {this.state.weight.toFixed(2)}
                            <input
                                type="range"
                                min="0"
                                max="2"
                                step="0.05"
                                value={this.state.weight}
                                onChange={(event) =>
                                    this.setState({
                                        weight: parseFloat(event.target.value),
                                    })
                                }
                                style={{ width: '100%' }}
                            />
                        </label>
                    </div>
                </div>
            );
        }
    };
}

// Register into the component manager
[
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
