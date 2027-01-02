import React from 'react';
import { FormGroup, InputGroup } from '@blueprintjs/core';
import { PersistentComponent } from '../../UIState';
import { registerComponent, ComponentRegister } from '../ComponentsManager';

const defaults = { directory: '', name: '', trigger: '', steps: 100, rank: 4, resolution: 512, lr: .0001, seed: 42 };
const labels = { directory: '训练图片目录', name: '输出名称', trigger: '触发词', steps: '训练步数',
    rank: 'Rank', resolution: '分辨率', lr: '学习率', seed: '随机种子' };
type Settings = typeof defaults;
class TrainingLoader extends PersistentComponent<{}, Settings> {
    state = { ...defaults };
    protected persistedFields = Object.keys(defaults) as (keyof Settings)[];
    onExecute() {
        const { directory, name, trigger, steps, rank, resolution, lr, seed } = this.state;
        if (!directory.trim() || !trigger.trim() || !/^[\p{L}\p{N}_-]{1,100}$/u.test(name))
            throw new Error('请选择数据集，填写触发词和输出名称');
        if (![steps, rank, resolution, seed].every(Number.isSafeInteger) || steps < 1 || steps > 100000 ||
            rank < 1 || rank > 128 || resolution < 256 || resolution > 1024 || resolution % 64 || !(lr > 0 && lr <= .1))
            throw new Error('检查训练参数，分辨率须为 256 至 1024 之间的 64 的倍数');
        return { function: 'ssui_image.Training.Training.load', params: { ...this.state,
            directory: directory.trim(), trigger: trigger.trim() } };
    }
    render() {
        return <div>
            <p>训练图片可配同名 .txt 描述。触发词会放在每条描述前。</p>
            {this.persistedFields.map(key => {
                const numeric = typeof defaults[key] === 'number';
                return <FormGroup key={key} label={labels[key]}>
                    <InputGroup aria-label={labels[key]} type={numeric ? 'number' : 'text'}
                        step={key === 'lr' ? .00001 : key === 'resolution' ? 64 : 1}
                        value={String(this.state[key])}
                        onChange={event => this.setState({ [key]: numeric ? event.target.valueAsNumber : event.target.value } as Pick<Settings, typeof key>)} />
                </FormGroup>;
            })}
            <small>保存到 models/lora/{this.state.name || '名称'}.safetensors，已有文件不会覆盖。</small>
        </div>;
    }
}
registerComponent({ name: 'LoraTrainingLoader', type: 'ssui_image.Training.Training',
    port: 'input', component: TrainingLoader } as ComponentRegister);
