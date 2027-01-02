import React from 'react';
import { Button, Checkbox, FormGroup, InputGroup, NumericInput } from '@blueprintjs/core';

export type Adapter = { path: string; weight: number; enabled: boolean };
export type Stack = { extras: Adapter[]; disabled: boolean };
export const emptyStack = (): Stack => ({ extras: [], disabled: false });

export function loraParams(path: string, weight: number, prefix = '', stack: Partial<Stack> = {}) {
    const rows = [{ path, weight, enabled: !stack.disabled }, ...(stack.extras || [])];
    const active = rows.filter(row => {
        if (!row.enabled) return false;
        if (!Number.isFinite(row.weight)) throw new Error('LoRA 权重必须是有效数字');
        return row.path.trim() && row.weight !== 0;
    });
    const paths = active.map(row => row.path.trim());
    const weights = active.map(row => row.weight);
    return {
        [prefix + 'lora_path']: paths.length > 1 ? paths : paths[0] || '',
        [prefix + 'lora_weight']: weights.length > 1 ? weights : weights[0] ?? (stack.disabled || path.trim() ? 0 : weight),
    };
}

type Props = Partial<Stack> & {
    family?: string;
    models?: { path: string; name: string; tags?: string[]; base_model?: string; description?: string }[];
    path: string; weight: number; label?: string; hint?: string;
    onPath: (path: string) => void; onWeight: (weight: number) => void;
    onStack?: (stack: Stack) => void;
};

export function LoraFields(props: Props) {
    const label = props.label || 'LoRA';
    const options = props.models?.filter(model =>
        model.tags?.includes('lora') && model.base_model === props.family);
    const rows = [{ path: props.path, weight: props.weight, enabled: !props.disabled }, ...(props.extras || [])];
    function update(next: Adapter[]) {
        const [first, ...extras] = next;
        props.onPath(first?.path ?? '');
        props.onWeight(first?.weight ?? 1);
        props.onStack?.({ extras, disabled: first ? !first.enabled : false });
    }
    return <fieldset style={{ border: 0, padding: 0, minWidth: 0 }}>
        <legend>{label}（可选）</legend>
        {rows.map((row, index) => {
            const name = index ? label + ' ' + (index + 1) : label;
            const change = (patch: Partial<Adapter>) =>
                update(rows.map((item, i) => i === index ? { ...item, ...patch } : item));
            const selected = options?.find(model => model.path === row.path);
            return <div key={index}>
                {!!options?.length && <>
                    <select aria-label={name + ' 模型库'} style={{ width: '100%' }} value={selected?.path || ''}
                        onChange={event => change({ path: event.target.value })}>
                        <option value="">从已安装的 LoRA 选择</option>
                        {options.map(model => <option key={model.path} value={model.path}>{model.name}</option>)}
                    </select>
                    {selected?.description && <small>{selected.description}</small>}
                    {selected && <Metadata key={selected.path} path={selected.path} />}
                </>}
                <FormGroup label={name + ' 文件'} helperText={props.hint || '本地权重路径，留空禁用'}>
                    <InputGroup aria-label={name + ' 文件'} value={row.path}
                        placeholder={props.hint || 'models/lora/example.safetensors'}
                        onChange={e => change({ path: e.target.value })} />
                </FormGroup>
                {(row.path.trim() || rows.length > 1) && <>
                    <FormGroup label={name + ' 权重'}>
                        <NumericInput aria-label={name + ' 权重'} fill stepSize={0.01} minorStepSize={0.001}
                            value={Number.isFinite(row.weight) ? row.weight : ''}
                            onValueChange={weight => change({ weight })} />
                    </FormGroup>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <Checkbox checked={row.enabled} onChange={() => change({ enabled: !row.enabled })}>启用</Checkbox>
                        <Button minimal icon="trash" aria-label={'删除 ' + name}
                            onClick={() => update(rows.filter((_, i) => i !== index))} />
                    </div>
                </>}
            </div>;
        })}
        {props.onStack && <Button minimal icon="plus" onClick={() =>
            update([...rows, { path: '', weight: 1, enabled: true }])}>添加 {label}</Button>}
    </fieldset>;
}


type Info = { preview?: string; triggers: string[]; tags: string[]; rank?: string; steps?: string };

function Metadata({ path }: { path: string }) {
    const [info, setInfo] = React.useState<Info>();
    const [copied, setCopied] = React.useState('');
    React.useEffect(() => {
        const controller = new AbortController();
        fetch('/api/adapter-info?path=' + encodeURIComponent(path), { signal: controller.signal })
            .then(response => response.ok ? response.json() : undefined)
            .then(data => { if (!controller.signal.aborted) setInfo(data); })
            .catch(() => {});
        return () => controller.abort();
    }, [path]);
    if (!info) return null;
    return <div style={{ margin: '8px 0', overflowWrap: 'anywhere' }}>
        {info.preview && <img style={{ maxWidth:'100%', maxHeight:200 }} src={info.preview} alt="LoRA 预览" />}
        <div>{info.rank && 'Rank ' + info.rank} {info.steps && info.steps + ' 步'}</div>
        {!!info.triggers.length && <div>触发词 {info.triggers.map(word =>
            <Button key={word} small title="复制触发词" onClick={async () => {
                try { await navigator.clipboard.writeText(word); setCopied(word); }
                catch { window.prompt('复制触发词', word); }
            }}>{word}{copied === word ? ' ✓' : ''}</Button>)}</div>}
        {!!info.tags.length && <small>高频训练标签 · {info.tags.join('、')}</small>}
    </div>;
}
