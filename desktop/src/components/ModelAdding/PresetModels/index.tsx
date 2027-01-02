import React, { useEffect, useRef, useState } from 'react';
import { Button, Icon, Tooltip, ProgressBar } from '@blueprintjs/core';
import styles from './style.module.css';
import { useTranslation } from 'react-i18next';
import TaskService, { type QueueTask } from '../../../services/TaskService';
import { getApiBaseUrl } from '../../../services/apiBase';

type SpeedRow = { host: string; mbps: number | null; latency: number | null };
const hosts = ['huggingface.co', 'modelscope.cn', 'hf-mirror.com'];

interface PresetModelMember {
    name: string;
    source: string;
    type?: string;
    base?: string;
    description?: string;
}

interface PresetModel {
    id: string;
    name: string;
    type: string;
    base?: string;
    source: string;
    description: string;
    imageUrl?: string;
    size?: string;
    bytes?: number;
    fileCount?: number;
    localCount?: number;
    /** 模型组包含的成员（主模型 + 配套辅助模型） */
    models?: PresetModelMember[];
}

interface PresetModelsProps {
    onModelSelect?: (model: PresetModel) => void;
}

export const PresetModels: React.FC<PresetModelsProps> = ({ onModelSelect }) => {
    const { t } = useTranslation();
    const [directory, setDirectory] = useState('');
    const [presets, setPresets] = useState<PresetModel[]>([]);
    const [loading, setLoading] = useState(true);
    const [loadError, setLoadError] = useState<string | null>(null);
    const [mode, setMode] = useState(() => window.localStorage?.getItem('preset.route') || 'auto');
    const [testing, setTesting] = useState(false);
    const [results, setResults] = useState<SpeedRow[]>([]);
    const choose = (value: string) => {
        setMode(value);
        window.localStorage?.setItem('preset.route', value);
    };
    const measure = async () => {
        setTesting(true);
        setResults([]);
        setError('');
        try {
            const response = await fetch(getApiBaseUrl() + '/api/preset_models/speed-test', { method: 'POST' });
            if (!response.ok) throw new Error();
            setResults((await response.json()).items);
        } catch {
            setError(t('acquire.speedError'));
        } finally {
            setTesting(false);
        }
    };
    const [tasks, setTasks] = useState<Record<string, QueueTask>>({});
    const [pending, setPending] = useState<Record<string, boolean>>({});
    const [error, setError] = useState('');
    const taskService = useRef(TaskService.getInstance());

    useEffect(() => {
        const fetchPresets = async () => {
            try {
                setLoading(true);
                const response = await fetch(`${getApiBaseUrl()}/api/preset_models`);
                if (!response.ok) {
                    throw new Error(`Failed to fetch preset models: ${response.status}`);
                }
                const data = await response.json();
                if (Array.isArray(data.items)) {
                    setPresets(data.items);
                    setDirectory(data.directory);
                } else {
                    throw new Error('Invalid preset models response');
                }
                setLoadError(null);
            } catch (error) {
                console.error('获取预设模型失败:', error);
                setLoadError(error instanceof Error ? error.message : 'Failed to fetch preset models');

            } finally {
                setLoading(false);
            }
        };
        fetchPresets();
    }, []);

    useEffect(() => {
        let alive = true;
        const refresh = async () => {
            try {
                const list = await taskService.current.fetchTasks();
                if (!alive) return;
                const latest: Record<string, QueueTask> = {};
                for (const task of list) {
                    const id = task.meta?.repo_id;
                    if (typeof id === 'string' && String(task.meta?.kind).startsWith('preset:') && !latest[id])
                        latest[id] = task;
                }
                setTasks(latest);
            } catch (err) {
                if (alive) setError(String(err));
            }
        };
        void refresh();
        const timer = setInterval(refresh, 5000);
        const unsubscribe = taskService.current.subscribe(task => {
            const id = task.meta?.repo_id;
            if (typeof id === 'string' && String(task.meta?.kind).startsWith('preset:'))
                setTasks(prev => ({ ...prev, [id]: task }));
        });
        return () => { alive = false; clearInterval(timer); unsubscribe(); };
    }, []);

    const handleDownload = async (model: PresetModel) => {
        onModelSelect?.(model);
        setPending(prev => ({ ...prev, [model.id]: true }));
        setError('');
        try {
            await taskService.current.createDownloadTask('preset:' + mode, model.name, undefined, model.id);
            const list = await taskService.current.fetchTasks();
            const task = list.find(item => item.meta?.repo_id === model.id);
            if (task) setTasks(prev => ({ ...prev, [model.id]: task }));
        } catch (err) {
            setError(String(err));
        } finally {
            setPending(prev => ({ ...prev, [model.id]: false }));
        }
    };

    if (loading && presets.length === 0) {
        return <div style={{ textAlign: 'center', padding: '40px' }}>{t('model.loading')}</div>;
    }

    if (loadError && presets.length === 0) {
        return <div style={{ color: 'red', textAlign: 'center', padding: '20px' }}>{loadError}</div>;
    }

    return (
        <div className={styles.presetModel}>
            <div className={styles.route}>
                <label>{t('acquire.route')} <select value={mode} onChange={event => choose(event.target.value)}>
                    {['auto', 'cn', 'global'].map(key => <option key={key} value={key}>{t('acquire.' + key)}</option>)}
                    {hosts.map(host => <option key={host} value={host}>{host}</option>)}
                </select></label>
                <span>{t('acquire.hint')}</span>
            </div>
            <div className={styles.route}>
                <Button icon="chart" loading={testing} onClick={measure}>{t('acquire.speed')}</Button>
                <span>{t('acquire.usage')}</span>
            </div>
            <div aria-live="polite">
                {results.map(({host, mbps, latency}, index) => (
                    <div className={styles.result} key={host}>
                        <strong>{host}</strong>
                        <span>{latency != null && t('acquire.latency') + ' ' + latency + ' ms'}</span>
                        <b>{mbps == null ? t('acquire.unavailable') : mbps + ' MB/s'}</b>
                        {mbps != null && <Button small active={mode === host} onClick={() => choose(host)}>
                            {index === 0 && t('acquire.best') + ' · '}{t('acquire.prefer')}
                        </Button>}
                    </div>
                ))}
            </div>
            {directory && <p className={styles.path}><Icon icon="folder-open" /> {directory}</p>}
            {error && <p role="alert">{error}</p>}
            <div className={styles.cardList}>
                {presets.map(model => {
                    const task = tasks[model.id];
                    const progress = task?.progress ?? 0;
                    const isDownloading = pending[model.id] || task?.status === 'waiting' || task?.status === 'processing';
                    const done = task?.status === 'completed';
                    const memberNames = (model.models || []).map(m => m.name);
                    return (
                        <div className={styles.card} key={model.id}>
                            <div className={styles.type}>{model.base || model.type}</div>
                            <div className={styles.image}>
                                {model.imageUrl ? (
                                    <img src={model.imageUrl} alt={model.name} />
                                ) : (
                                    <div className={styles.placeholder}>{model.name}</div>
                                )}
                            </div>
                            <div className={styles.info}>
                                <div className={styles.name}>{model.name}
                                    <small>{model.bytes ? (model.bytes / 2 ** 30).toFixed(2) + ' GiB · ' : ''}
                                        {model.fileCount && <>{done ? model.fileCount : model.localCount ?? 0}/{model.fileCount} {t('acquire.files')}</>}</small>
                                    {done && <small>✓ {t('acquire.done')}</small>}
                                    {isDownloading && <small>{progress}% · {String(task?.meta?.host ?? '')}</small>}
                                    {task?.status === 'failed' && <small role="alert">{task.error}</small>}
                                </div>
                                <div className={styles.actions}>
                                    <Button
                                        text={isDownloading ? t('model.actions.downloading', { progress }) : t(done || (model.fileCount && model.localCount === model.fileCount) ? 'acquire.verify' : 'model.actions.download')}
                                        intent="primary"
                                        loading={isDownloading}
                                        onClick={() => handleDownload(model)}
                                    />
                                </div>
                            </div>
                            {isDownloading && (
                                <div className={styles.progressWrap}>
                                    <ProgressBar
                                        value={progress / 100}
                                        intent="primary"
                                        animate={progress < 100}
                                    />
                                </div>
                            )}
                            <div className={styles.infoButton}>
                                <Tooltip
                                    content={
                                        <div className={styles.tooltip}>
                                            {model.description && (
                                                <div className={styles.tooltipItem}>{model.description}</div>
                                            )}
                                            {memberNames.map((name, index) => (
                                                <div key={index} className={styles.tooltipItem}>{name}</div>
                                            ))}
                                        </div>
                                    }
                                    position="right"
                                >
                                    <Icon icon="info-sign" />
                                </Tooltip>
                            </div>
                        </div>
                    );
                })}
            </div>
        </div>
    );
};

export default PresetModels;
