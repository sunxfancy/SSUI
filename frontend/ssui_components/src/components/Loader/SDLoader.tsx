import { LoraFields, loraParams, emptyStack } from './LoraFields';
import React from 'react';
import { PersistentComponent } from '../../UIState';

interface SDModel {
    name: string;
    path: string;
    description?: string;
    tags?: string[];
}
function getModelLoader(type: 'sd-1' | 'sdxl', secondary_tag?: string, functionName?: string) {
    return class SDModelLoader extends PersistentComponent<{}, any> {
        protected persistedFields = ['extras', 'disabled', 'filePath', 'loraPath', 'loraWeight'];
        state = {
            ...emptyStack(),
            filePath: '', loraPath: '', loraWeight: 1,
            models: [] as SDModel[],
            installed: [] as SDModel[],
            loading: false,
            error: null as string | null
        };

        componentDidMount() {
        super.componentDidMount();
            this.fetchModels();
        }

        async fetchModels() {
            this.setState({ loading: true, error: null });
            try {

                // 获取所有可用模型
                const modelsResponse = await fetch('/api/available_models');
                if (!modelsResponse.ok) {
                    throw new Error('获取模型列表失败');
                }
                const allModels = await modelsResponse.json();

                // 筛选出SD1可用的模型（标签中包含sd1的模型）
                let sd1Models = allModels.filter((model: any) =>
                    (model.base_model || '').includes(`${type}`) &&
                    !(model.tags || []).includes('controlnet')
                );

                if (!secondary_tag) {
                    sd1Models = sd1Models.filter((model: SDModel) => !model.tags?.includes('lora') && !model.tags?.includes('controlnet'));
                }
                if (secondary_tag) {
                    sd1Models = sd1Models.filter((model: any) =>
                        (model.tags || []).includes(secondary_tag)
                    );
                }

                this.setState({
                    models: sd1Models,
                    installed: allModels,
                    loading: false
                });
            } catch (error) {
                console.error('获取模型列表失败:', error);
                this.setState({
                    error: error instanceof Error ? error.message : '获取模型列表失败',
                    loading: false
                });
            }
        }

        onExecute() {
            let fn = functionName;
            if (!fn) {
                if (type === 'sd-1') {
                    fn = 'ssui_image.SD1.SD1Model.load';
                } else if (type === 'sdxl') {
                    fn = 'ssui_image.SDXL.SDXLModel.load';
                }
            }
            return { 'function': fn, 'params': { 'path': this.state.filePath, ...(secondary_tag ? { weight: this.state.loraWeight } : loraParams(this.state.loraPath, this.state.loraWeight, '', this.state)) } };
        }

        render() {
            const { models, loading, error } = this.state;

            return (
                <div>
                    {loading ? (
                        <div>Loading...</div>
                    ) : error ? (
                        <div style={{ color: 'red' }}>{error}</div>
                    ) : models.length > 0 ? (
                        <div>
                            <select
                                value={this.state.filePath}
                                onChange={this.handleModelSelect}
                                style={{ width: '100%', marginBottom: '10px' }}
                            >
                                <option value="">Select model...</option>
                                {models.map((model, index) => (
                                    <option key={index} value={model.path}>
                                        {model.name}
                                    </option>
                                ))}
                            </select>
                        </div>
                    ) : (
                        <div>No {type} compatible models found</div>
                    )}
                    {secondary_tag ? <label>LoRA 权重<input type="number" step="0.1" value={this.state.loraWeight}
                        onChange={e => this.setState({ loraWeight: e.target.valueAsNumber })} /></label> : <LoraFields family={type} models={this.state.installed}
                    extras={this.state.extras} disabled={this.state.disabled} onStack={stack => this.setState(stack)}
                    path={this.state.loraPath} weight={this.state.loraWeight}
                    onPath={loraPath => this.setState({ loraPath })} onWeight={loraWeight => this.setState({ loraWeight })} />}
                </div>
            );
        }

        handleModelSelect = (event: React.ChangeEvent<HTMLSelectElement>) => {
            const selectedPath = event.target.value;
            if (selectedPath) {
                this.setState({ filePath: selectedPath });
            }
        }
    }
}


class FluxModelLoader extends PersistentComponent<{}, any> {
    protected persistedFields = ['extras', 'disabled', 'modelPath', 't5EncoderPath', 'clipPath', 'vaePath', 'loraPath', 'loraWeight'];
    state = {
        ...emptyStack(),
        modelPath: '',
        t5EncoderPath: '',
        clipPath: '',
        vaePath: '', loraPath: '', loraWeight: 1,
        models: [] as SDModel[],
        installed: [] as SDModel[],
        t5EncoderModels: [] as SDModel[],
        clipModels: [] as SDModel[],
        vaeModels: [] as SDModel[],
        loading: false,
        error: null as string | null
    };

    componentDidMount() {
        super.componentDidMount();
        this.fetchModels();
    }

    async fetchModels() {
        this.setState({ loading: true, error: null });
        try {
            // 获取所有可用模型
            const modelsResponse = await fetch('/api/available_models');
            if (!modelsResponse.ok) {
                throw new Error('Failed to fetch model list');
            }
            const allModels = await modelsResponse.json();

            // 筛选出 Flux 相关模型
            const sdModels = allModels.filter((model: any) =>
                model.base_model === 'flux' && !model.tags?.includes('lora') && !model.tags?.includes('controlnet') && !model.tags?.includes('vae')
            );
            const t5EncoderModels = allModels.filter((model: any) =>
                (model.base_model || '').includes(`any`) && (model.tags || []).includes(`t5`)
            );
            const clipModels = allModels.filter((model: any) =>
                (model.base_model || '').includes(`any`) && !(model.tags || []).includes(`t5`)
            );
            const vaeModels = allModels.filter((model: any) =>
                (model.base_model || '').includes(`flux`) && (model.tags || []).includes(`vae`)
            );

            this.setState({
                models: sdModels,
                installed: allModels,
                t5EncoderModels: t5EncoderModels,
                clipModels: clipModels,
                vaeModels: vaeModels,
                loading: false
            });
        } catch (error) {
            console.error('获取模型列表失败:', error);
            this.setState({
                error: error instanceof Error ? error.message : 'Failed to fetch model list',
                loading: false
            });
        }
    }

    onExecute() {
        return { 'function': 'ssui_image.Flux.FluxModel.load', 'params': { 'model_path': this.state.modelPath, 't5_encoder_path': this.state.t5EncoderPath, 'clip_path': this.state.clipPath, 'vae_path': this.state.vaePath, ...loraParams(this.state.loraPath, this.state.loraWeight, '', this.state) } };
    }

    renderModelSelect(models: SDModel[], model_name: string, onChange: (event: React.ChangeEvent<HTMLSelectElement>) => void) {
        return (
            <select
                onChange={onChange}
                style={{ width: '100%', marginBottom: '10px' }}
            >
                <option value="">Select {model_name} model...</option>
                {models.map((model, index) => (
                    <option key={index} value={model.path}>
                        {model.name}
                    </option>
                ))}
            </select>
        );
    }
    render() {
        const { models, t5EncoderModels, clipModels, vaeModels, loading, error } = this.state;

        return (
            <div>
                {loading ? (
                    <div>Loading...</div>
                ) : error ? (
                    <div style={{ color: 'red' }}>{error}</div>
                ) : (
                    <div>
                        {this.renderModelSelect(models, 'flux', this.handleModelSelect('modelPath'))}
                        {this.renderModelSelect(t5EncoderModels, 't5_encoder', this.handleModelSelect('t5EncoderPath'))}
                        {this.renderModelSelect(clipModels, 'clip', this.handleModelSelect('clipPath'))}
                        {this.renderModelSelect(vaeModels, 'vae', this.handleModelSelect('vaePath'))}
                    </div>
                )}
                <LoraFields family="flux" models={this.state.installed}
                    extras={this.state.extras} disabled={this.state.disabled} onStack={stack => this.setState(stack)}
                    path={this.state.loraPath} weight={this.state.loraWeight}
                    onPath={loraPath => this.setState({ loraPath })} onWeight={loraWeight => this.setState({ loraWeight })} />
            </div>
        );
    }

    handleModelSelect = (model_name: string) =>
        (event: React.ChangeEvent<HTMLSelectElement>) => {
            const selectedPath = event.target.value;
            if (selectedPath) {
                this.setState({ [model_name]: selectedPath });
            }
        }

}

class Flux2KleinModelLoader extends PersistentComponent<{}, any> {
    protected persistedFields = ['extras', 'disabled', 'modelPath', 'cpuOffload', 'dtype', 'loraPath', 'loraWeight'];
    state = {
        ...emptyStack(),
        modelPath: '',
        cpuOffload: true,
        loraPath: '', loraWeight: 1,
        dtype: 'bfloat16',
        models: [] as SDModel[],
        installed: [] as SDModel[],
        loading: false,
        error: null as string | null
    };

    componentDidMount() {
        super.componentDidMount();
        this.fetchModels();
    }

    async fetchModels() {
        this.setState({ loading: true, error: null });
        try {
            const response = await fetch('/api/available_models');
            if (!response.ok) throw new Error('Failed to fetch model list');
            const allModels = await response.json();
            this.setState({
                installed: allModels,
                models: allModels.filter((model: any) =>
                    model.base_model === 'flux-2' && !model.tags?.includes('lora') && !model.tags?.includes('controlnet')
                ),
                loading: false
            });
        } catch (error) {
            this.setState({
                error: error instanceof Error ? error.message : 'Failed to fetch model list',
                loading: false
            });
        }
    }

    onExecute() {
        return {
            'function': 'ssui_image.Flux2.Flux2KleinModel.load',
            'params': {
                'model_path': this.state.modelPath,
                'cpu_offload': this.state.cpuOffload,
                'dtype': this.state.dtype,
                ...loraParams(this.state.loraPath, this.state.loraWeight, '', this.state)
            }
        };
    }

    render() {
        const { models, loading, error } = this.state;
        if (loading) return <div>Loading...</div>;
        if (error) return <div style={{ color: 'red' }}>{error}</div>;
        return (
            <div>
                <select
                    value={this.state.modelPath}
                    onChange={(event) => this.setState({ modelPath: event.target.value })}
                    style={{ width: '100%', marginBottom: '10px' }}
                >
                    <option value="">Select FLUX.2 Klein model...</option>
                    {models.map((model, index) => (
                        <option key={index} value={model.path}>{model.name}</option>
                    ))}
                </select>
                <LoraFields family="flux-2" models={this.state.installed}
                    extras={this.state.extras} disabled={this.state.disabled} onStack={stack => this.setState(stack)}
                    path={this.state.loraPath} weight={this.state.loraWeight}
                    onPath={loraPath => this.setState({ loraPath })} onWeight={loraWeight => this.setState({ loraWeight })} />
                <label style={{ display: 'block', marginBottom: '8px' }}>
                    <input
                        type="checkbox"
                        checked={this.state.cpuOffload}
                        onChange={(event) => this.setState({ cpuOffload: event.target.checked })}
                    />{' '}CPU offload (recommended for 12–16 GB VRAM)
                </label>
                <select
                    value={this.state.dtype}
                    onChange={(event) => this.setState({ dtype: event.target.value })}
                    style={{ width: '100%' }}
                >
                    <option value="bfloat16">bfloat16</option>
                    <option value="float16">float16</option>
                    <option value="float32">float32</option>
                </select>
            </div>
        );
    }
}

// Register into the component manager
import { registerComponent, ComponentRegister } from '../ComponentsManager';

[
    { 'name': 'SD1ModelLoader', 'type': 'ssui_image.SD1.SD1Model', 'port': 'input', 'component': getModelLoader("sd-1"), } as ComponentRegister,
    { 'name': 'SDXLModelLoader', 'type': 'ssui_image.SDXL.SDXLModel', 'port': 'input', 'component': getModelLoader("sdxl"), } as ComponentRegister,
    { 'name': 'FluxModelLoader', 'type': 'ssui_image.Flux.FluxModel', 'port': 'input', 'component': FluxModelLoader, } as ComponentRegister,
    { 'name': 'Flux2KleinModelLoader', 'type': 'ssui_image.Flux2.Flux2KleinModel', 'port': 'input', 'component': Flux2KleinModelLoader, } as ComponentRegister,
    { 'name': 'SD1LoraLoader', 'type': 'ssui_image.SD1.SD1Lora', 'port': 'input', 'component': getModelLoader("sd-1", "lora", "ssui_image.SD1.SD1Lora.load_one"), } as ComponentRegister,
    { 'name': 'SDXLLoraLoader', 'type': 'ssui_image.SDXL.SDXLLora', 'port': 'input', 'component': getModelLoader("sdxl", "lora", "ssui_image.SDXL.SDXLLora.load_one"), } as ComponentRegister,
].forEach(registerComponent);
