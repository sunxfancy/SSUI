import React from 'react';
import { Button, Callout, Collapse, Icon, MenuItem, NonIdealState, Spinner, Tag } from "@blueprintjs/core";
import { ItemPredicate, ItemRenderer, Select } from "@blueprintjs/select";
import { ComponentTabRef, PersistentComponent, UIStateScope } from "ssui_components";
import type { ApiComponents } from "ssui_components";
import { DetailsPanel } from "./Details";
import { ContextEditor, SessionAccess, SharedSettings, useSessions } from '../conversation/SessionState';
import { registerUIProvider, UIProvider } from '../UIProvider';
import { useConfig } from '../../config';
import { ViewSwitcher } from "../common/ViewSwitcher";
import './FunctionalUI.css';
import "normalize.css";
import "@blueprintjs/core/lib/css/blueprint.css";
import "@blueprintjs/icons/lib/css/blueprint-icons.css";

interface Callable { rank: number; name: string; }

function newTaskId() {
    if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();
    // HTTP LAN origins expose getRandomValues but may lack randomUUID.
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    return Array.from(bytes, (byte, index) =>
        ([4, 6, 8, 10].includes(index) ? '-' : '') + byte.toString(16).padStart(2, '0')).join('');
}
type Params = ApiComponents['schemas']['ScriptFunctionInfo'];
type ScriptMeta = ApiComponents['schemas']['ScriptMeta'];
type FunctionMeta = ScriptMeta['functions'];
interface FunctionalUIProps { path: string; autoOpenDetails?: boolean; sessions?: SessionAccess | null; }
interface FunctionalUIState {
    functions: FunctionMeta | null;
    loading: boolean;
    error: Error | null;
    selectedFunc: Callable | undefined;
    isOpen: boolean;
    root_path: string;
    running: boolean;
    cancelled: boolean;
    cancelling: boolean;
    cancelError: string | null;
    runError: string | null;
    hasRun: boolean;
}

export class FunctionalUI extends PersistentComponent<FunctionalUIProps, FunctionalUIState> {
    protected persistedFields: (keyof FunctionalUIState)[] = ['selectedFunc', 'isOpen'];
    state: FunctionalUIState = {
        functions: null, loading: true, error: null, selectedFunc: undefined,
        isOpen: Boolean(this.props.autoOpenDetails), root_path: '', running: false,
        runError: null, hasRun: false, cancelled: false, cancelling: false, cancelError: null,
    };

    private refInputs = new Map<string, React.RefObject<ComponentTabRef>>();
    private refOutputs = new Map<string, React.RefObject<ComponentTabRef>>();
    private details: React.RefObject<DetailsPanel> = React.createRef();
    private runPending = false;
    private metaRequest?: AbortController;
    private executeRequest?: AbortController;
    private taskId?: string;
    private lastScalars = new Map<string, unknown>();

    restoreScalars = () => {
        for (const [name, value] of this.lastScalars) {
            this.refInputs.get(name)?.current?.onUpdate(value);
        }
    };

    componentDidMount() { super.componentDidMount(); this.queryScriptMeta(); }

    componentDidUpdate(prevProps: FunctionalUIProps) {
        super.componentDidUpdate();
        if (prevProps.path !== this.props.path) this.queryScriptMeta();
        if (!prevProps.autoOpenDetails && this.props.autoOpenDetails) this.setState({ isOpen: true });
    }

    componentWillUnmount() {
        this.metaRequest?.abort();
        this.executeRequest?.abort();
        this.taskId = undefined;
    }

    async queryScriptMeta(): Promise<void> {
        this.metaRequest?.abort();
        this.executeRequest?.abort();
        const request = new AbortController();
        this.metaRequest = request;
        this.lastScalars.clear();
        this.taskId = undefined;
        this.runPending = false;
        this.refInputs.clear();
        this.refOutputs.clear();
        this.setState({ loading: true, error: null, functions: null, running: false, runError: null, hasRun: false, cancelled: false, cancelling: false, cancelError: null });
        try {
            const response = await fetch('/api/script?' + new URLSearchParams({ script_path: this.props.path }), { signal: request.signal });
            if (!response.ok) throw new Error(`无法读取脚本信息（${response.status}）`);
            const data = await response.json() as ScriptMeta;
            if (request !== this.metaRequest || request.signal.aborted) return;
            if (!data.functions || typeof data.functions !== 'object') throw new Error('Invalid script metadata');
            for (const meta of Object.values(data.functions)) {
                if (typeof meta === 'string') continue;
                if (!meta || typeof meta.params !== 'object' || !meta.params || !Array.isArray(meta.returns) ||
                    !Object.values(meta.params).every(value => typeof value === 'string') ||
                    !meta.returns.every(value => typeof value === 'string')) throw new Error('Invalid function metadata');
            }
            const names = this.getFunctionNames(data.functions);
            if (this.state.selectedFunc && !names.includes(this.state.selectedFunc.name)) this.setState({ selectedFunc: undefined });
            this.setState({ functions: data.functions, loading: false, error: null, root_path: data.root_path ?? '' });
        } catch (error) {
            if (request !== this.metaRequest || request.signal.aborted) return;
            if (error instanceof DOMException && error.name === 'AbortError') return;
            this.setState({ loading: false, error: error instanceof Error ? error : new Error('读取脚本时发生未知错误') });
        }
    }

    getRef = (key: string, container: Map<string, React.RefObject<ComponentTabRef>>) => {
        const existing = container.get(key);
        if (existing) return existing;
        const ref = React.createRef<ComponentTabRef>();
        container.set(key, ref);
        return ref;
    };

    getFunctionNames = (meta: FunctionMeta) => Object.entries(meta)
        .filter(([, value]) => typeof value !== 'string')
        .map(([key]) => key);

    handleSelectFunc = (func: Callable) => {
        if (this.runPending) return;
        this.lastScalars.clear();
        this.executeRequest?.abort();
        this.refInputs.clear();
        this.refOutputs.clear();
        this.setState({ selectedFunc: func, running: false, runError: null, hasRun: false, cancelled: false });
    };

    toggleDetails = () => this.setState(state => ({ isOpen: !state.isOpen }));

    handleCancel = async (): Promise<void> => {
        const id = this.taskId;
        if (!id || this.state.cancelling) return;
        this.setState({ cancelling: true, cancelError: null });
        try {
            const response = await fetch(`/api/tasks/${id}/cancel`, {
                method: 'POST', signal: this.executeRequest?.signal,
            });
            if (!response.ok) throw new Error(`取消请求失败（${response.status}）`);
            if ((await response.json())?.success !== true) {
                throw new Error('未取消任务。仅排队中的任务可取消，请等待执行结果。');
            }
            // Only the execute response confirms the terminal state.
        } catch (error) {
            if (id === this.taskId) this.setState({
                cancelling: false, cancelError: error instanceof Error ? error.message : String(error),
            });
        }
    };

    handleRun = async (): Promise<void> => {
        const { functions, selectedFunc, loading } = this.state;
        if (!functions || loading || this.runPending) return;
        const selected = selectedFunc?.name ?? this.getFunctionNames(functions)[0];
        const meta = functions[selected];
        if (!meta || typeof meta === 'string') return;
        const conversation = meta.conversation;
        const snapshot = conversation ? this.props.sessions?.get(selected, conversation) : undefined;
        this.executeRequest?.abort();
        const request = new AbortController();
        this.executeRequest = request;
        this.runPending = true;
        this.setState({ running: true, runError: null, cancelled: false, hasRun: false, cancelling: false, cancelError: null });
        try {
            const params: Record<string, unknown> = {};
            for (const key of Object.keys(meta.params)) {
                if (conversation && key === conversation.context_param) {
                    if (!snapshot) throw new Error('共享会话尚未准备好');
                    params[key] = snapshot.context;
                    continue;
                }
                const input = this.refInputs.get(key)?.current;
                if (!input) throw new Error(`Input is not ready: ${key}`);
                params[key] = input.onExecute();
            }
            const details = this.details.current?.onExecute() ?? {};
            this.taskId = newTaskId();
            this.lastScalars = new Map(Object.entries(params).filter(([key, value]) =>
                key !== conversation?.context_param && /^(builtins\.)?(str|float|int|bool)$/.test(meta.params[key]) &&
                (typeof value === 'string' || typeof value === 'boolean' || Number.isFinite(value))));
            const response = await fetch('/api/execute?' + new URLSearchParams({ script_path: this.props.path, callable: selected }), {
                method: 'POST', headers: { 'Content-Type': 'application/json', 'X-SSUI-Task-Id': this.taskId },
                body: JSON.stringify({ params, details }), signal: request.signal,
            });
            if (!response.ok) {
                let message = await response.text();
                try {
                    const detail = JSON.parse(message).detail;
                    if (typeof detail === 'string') message = detail;
                } catch { /* Plain text error. */ }
                throw new Error(message || `执行失败（${response.status}）`);
            }
            const data = await response.json() as unknown;
            if (request !== this.executeRequest || request.signal.aborted) return;
            if (!Array.isArray(data)) {
                if (data && typeof data === 'object' && 'cancelled' in data && data.cancelled === true) {
                    this.setState({ cancelled: true });
                    return;
                }
                const message = data && typeof data === 'object' && 'error' in data
                    ? String((data as { error: unknown }).error)
                    : '执行器返回了无法识别的结果格式';
                throw new Error(message);
            }
            const outputNames = meta.returns.map((_type, index) => String(index));
            if (data.length !== outputNames.length) throw new Error('Unexpected output count');
            if (conversation && snapshot) {
                const prompt = params[conversation.prompt_param];
                if (typeof prompt !== 'string') throw new Error('对话输入必须是文本');
                this.props.sessions!.commit(selected, conversation, snapshot, prompt, data);
            }
            data.forEach((item, index) => this.refOutputs.get(outputNames[index])?.current?.onUpdate(item));
            this.setState({ runError: null, hasRun: true });
        } catch (error) {
            if (request === this.executeRequest && !request.signal.aborted) {
                this.setState({ runError: error instanceof Error ? error.message : String(error) });
            }
        } finally {
            if (request === this.executeRequest) {
                this.runPending = false;
                this.taskId = undefined;
                if (!request.signal.aborted) this.setState({ running: false, cancelling: false, cancelError: null });
            }
        }
    };

    renderSelect = (names: string[]): JSX.Element => {
        const items = names.map((name, index) => ({ name, rank: index + 1 }));
        const filter: ItemPredicate<Callable> = (query, func, _index, exact) =>
            exact ? func.name.toLowerCase() === query.trim().toLowerCase() : func.name.toLowerCase().includes(query.trim().toLowerCase());
        const renderer: ItemRenderer<Callable> = (func, { handleClick, handleFocus, modifiers }) => modifiers.matchesPredicate ? (
            <MenuItem active={modifiers.active} disabled={modifiers.disabled} key={func.name} icon="function" label={`#${func.rank}`}
                onClick={handleClick} onFocus={handleFocus} roleStructure="listoption" text={func.name} />
        ) : null;
        return (
            <Select<Callable> items={items} itemPredicate={filter} itemRenderer={renderer}
                popoverTargetProps={{ 'aria-label': 'Select function' }}
                noResults={<MenuItem disabled text="没有匹配的函数" roleStructure="listoption" />}
                onItemSelect={this.handleSelectFunc} popoverProps={{ minimal: true, matchTargetWidth: true }}>
                <Button disabled={this.state.running} className="functional-ui-select" alignText="left" icon="function"
                    text={this.state.selectedFunc?.name ?? names[0]} rightIcon="chevron-down" />
            </Select>
        );
    };

    renderPorts = (meta: Params, port: 'input' | 'output', functionName: string): JSX.Element => {
        const entries: [string, string][] = port === 'input'
            ? Object.entries(meta.params).filter(([name]) => name !== meta.conversation?.context_param)
            : meta.returns.map((type, index) => [String(index), type]);
        const refs = port === 'input' ? this.refInputs : this.refOutputs;
        if (!entries.length) return (
            <div className="functional-ui-empty-port"><Icon icon={port === 'input' ? 'inbox' : 'export'} size={18} />
                <span>{port === 'input' ? '此函数无需输入' : '此函数没有返回值'}</span></div>
        );
        return <div className="functional-ui-port-list">{entries.map(([name, type], index) => (
            <section className="functional-ui-card" key={`${functionName}-${port}-${name}`}>
                <div className="functional-ui-card-index">{String(index + 1).padStart(2, '0')}</div>
                <SharedSettings name={`${functionName}/${port}/${name}`}><ComponentTabRef name={port === 'output' ? `output_${name}` : name} root_path={this.state.root_path}
                    script_path={this.props.path} type={type} port={port} ref={this.getRef(name, refs)} /></SharedSettings>
            </section>
        ))}</div>;
    };

    renderContent = (meta: FunctionMeta): JSX.Element => {
        const names = this.getFunctionNames(meta);
        if (!names.length) {
            const message = typeof meta.error === 'string' ? meta.error : '该文件中没有可运行的 Python 函数';
            return <NonIdealState icon="search" title="没有可运行函数" description={message} />;
        }
        const selected = this.state.selectedFunc?.name ?? names[0];
        const selectedMeta = meta[selected];
        if (!selectedMeta || typeof selectedMeta === 'string') {
            return <NonIdealState icon="error" title="函数信息无效" description="脚本返回了无法识别的函数定义。" />;
        }
        const inputCount = Object.keys(selectedMeta.params).length;
        const outputCount = selectedMeta.returns.length;
        return <div className="functional-ui-workspace">
            <section className="functional-ui-commandbar" aria-label="运行配置">
                <div className="functional-ui-function-picker"><span className="functional-ui-label">运行函数</span>{this.renderSelect(names)}</div>
                <div className="functional-ui-meta" aria-label="函数摘要">
                    <Tag minimal icon="import">{inputCount} 个输入</Tag><Tag minimal icon="export">{outputCount} 个输出</Tag>
                </div>
                <Button className="functional-ui-details-toggle" minimal icon="settings"
                    rightIcon={this.state.isOpen ? 'chevron-up' : 'chevron-down'} onClick={this.toggleDetails}
                    aria-expanded={this.state.isOpen}>高级参数</Button>
            </section>
            <Collapse isOpen={this.state.isOpen} keepChildrenMounted><div className="functional-ui-details-shell">
                <SharedSettings name={`${selected}/details`}><DetailsPanel key={`${this.props.path}:${selected}`} path={this.props.path} selected={selected} ref={this.details} /></SharedSettings>
            </div></Collapse>
            {this.state.running && <Callout intent={this.state.cancelError ? 'warning' : 'primary'}>
                <Button small onClick={this.handleCancel} disabled={this.state.cancelling} aria-label="取消排队任务">
                    {this.state.cancelling ? '正在取消…' : '取消排队任务'}
                </Button>{' '}{this.state.cancelError || '任务开始执行后无法取消。'}
            </Callout>}
            {this.state.cancelled && <Callout role="status">任务已取消</Callout>}
            {this.state.runError && <Callout role="alert" className="functional-ui-run-error" intent="danger" icon="error" title="运行失败">{this.state.runError}</Callout>}
            {selectedMeta.conversation && <ContextEditor name={selected} conversation={selectedMeta.conversation} disabled={this.state.running} />}
            <div className="functional-ui-stage">
                <section className="functional-ui-column functional-ui-column-input">
                    <header className="functional-ui-column-header"><div><span className="functional-ui-eyebrow">Configure</span><h2>输入</h2></div><span>{inputCount}</span></header>
                    {this.lastScalars.size > 0 && !this.state.running &&
                        <Button minimal icon="undo" onClick={this.restoreScalars}>恢复上次标量参数</Button>}
                    {this.renderPorts(selectedMeta, 'input', selected)}
                </section>
                <div className="functional-ui-run-rail"><div className="functional-ui-rail-line" />
                    <Button className="functional-ui-run-button" intent="primary" icon={this.state.running ? undefined : 'play'}
                        onClick={this.handleRun} disabled={this.state.running} aria-label={this.state.running ? '正在运行' : `运行 ${selected}`}>
                        {this.state.running ? <Spinner size={18} /> : '运行'}
                    </Button>
                    <div aria-live="polite" className={`functional-ui-run-status${this.state.hasRun ? ' is-complete' : ''}`}>
                        {this.state.running ? (this.state.cancelling ? '取消中' : '等待结果') :
                            this.state.cancelled ? '已取消' : this.state.runError ? '失败' :
                            this.state.hasRun ? <><Icon icon="tick-circle" size={14} /> 已完成</> : 'READY'}
                    </div>
                </div>
                <section className="functional-ui-column functional-ui-column-output">
                    <header className="functional-ui-column-header"><div><span className="functional-ui-eyebrow">Inspect</span><h2>结果</h2></div><span>{outputCount}</span></header>
                    <div hidden={!this.state.hasRun}>{this.renderPorts(selectedMeta, 'output', selected)}</div>
                </section>
            </div>
        </div>;
    };

    render(): JSX.Element {
        const filename = this.props.path.split(/[\\/]/).pop() || '未选择脚本';
        return <div className="functional-ui-root">
            <header className="functional-ui-header"><div className="functional-ui-title-block">
                <div className="functional-ui-mark" aria-hidden="true"><Icon icon="function" size={20} /></div>
                <div><span className="functional-ui-kicker">FUNCTION CONSOLE</span><h1>{filename}</h1>
                    <p title={this.props.path}>{this.props.path || '选择一个 Python 脚本开始'}</p></div>
            </div><ViewSwitcher path={this.props.path} currentView="functional" /></header>
            {this.state.loading ? <div className="functional-ui-loading"><Spinner size={28} /><span>正在分析脚本…</span></div>
                : this.state.error ? <NonIdealState icon="error" title="无法打开脚本" description={this.state.error.message}
                    action={<Button icon="refresh" onClick={() => this.queryScriptMeta()}>重试</Button>} />
                : this.state.functions ? this.renderContent(this.state.functions) : null}
        </div>;
    }
}

const FunctionalUIView: React.FC<FunctionalUIProps> = ({ path }) => {
    const { config } = useConfig();
    return <FunctionalUI path={path} autoOpenDetails={config.auto_open_details} sessions={useSessions()} />;
};

export class FunctionalUIProvider implements UIProvider {
    getName(): string { return 'functional'; }
    getUI(path: string): JSX.Element { return <FunctionalUIView path={path} />; }
}

export default FunctionalUI;
