import { useState, useEffect } from 'react';
import {VideoStudio} from '../../VideoStudio';
import Queue from "../Queue";
import { Button, Tabs, Tab, Card, Elevation } from '@blueprintjs/core';
import CivitaiModels from './CivitaiModels';
import LocalModels from './LocalModels/index.tsx';
import HuggingfaceModels from './HuggingfaceModels';
import { TauriModelsProvider } from '../../providers/TauriModelsProvider';
import { ModelsProvider } from '../../providers/IModelsProvider';
import { TauriDownloaderProvider } from '../../providers/TauriDownloaderProvider';
import type { DownloadTask, IDownloaderProvider } from '../../providers/IDownloaderProvider';
import styles from './style.module.css';
import PresetModels from './PresetModels/index.tsx';
import { useTranslation } from 'react-i18next';

interface ModelAddingPageProps {
    initialTab?: 'preset' | 'civitai' | 'huggingface' | 'modelscope' | 'local';
    modelsProvider?: ModelsProvider;
    downloaderProvider?: IDownloaderProvider;
}

function NativeDownloads({ provider }: { provider?: IDownloaderProvider }) {
    const [items, setItems] = useState<DownloadTask[]>([]);
    const { t } = useTranslation();
    useEffect(() => {
        let active = true;
        const refresh = async () => {
            try {
                const tasks = await source.getDownloadTasks();
                if (active) setItems([...tasks]);
            } catch (err) {
                if (active) console.warn(err);
            }
        };
        const source: IDownloaderProvider = provider ?? new TauriDownloaderProvider(refresh);
        void refresh();
        return () => {
            active = false;
            if (!provider && source instanceof TauriDownloaderProvider) source.destroy();
        };
    }, [provider]);
    if (!items.length) return null;
    return <section>
        <h3>Civitai</h3>
        {items.map(item => <p key={item.id}>
            {item.model.name} · {t('queue.status.' + (item.status === 'pending' ? 'waiting' :
                item.status === 'downloading' ? 'processing' : item.status))} · {item.progress}% {item.error}
        </p>)}
    </section>;
}

const ModelAddingPage: React.FC<ModelAddingPageProps> = ({ initialTab = 'preset', modelsProvider: suppliedModelsProvider, downloaderProvider }) => {
    const [selectedTabId, setSelectedTabId] = useState<string>(initialTab);
    const [tasks, showTasks] = useState(false);
    const { t } = useTranslation();
    const [defaultModelsProvider] = useState(() => suppliedModelsProvider ?? new TauriModelsProvider());
    const modelsProvider = suppliedModelsProvider ?? defaultModelsProvider;
    const handleTabChange = (newTabId: string) => {
        setSelectedTabId(newTabId);
    };

    const renderPresetModelsTab = () => {
        return (
            <Card elevation={Elevation.ZERO}>
                <PresetModels onModelSelect={(preset) => {
                    console.log('Selected model:', preset);
                }} />
            </Card>
        );
    };

    const renderCivitaiTab = () => {
        return (
            <Card elevation={Elevation.ZERO}>
                <CivitaiModels
                    downloaderProvider={downloaderProvider}
                    onModelSelect={(model) => {
                        console.log('Selected model:', model);
                    }}
                />
            </Card>
        );
    };

    const renderHuggingfaceTab = () => {
        return (
            <Card elevation={Elevation.ZERO}>
                <HuggingfaceModels />
            </Card>
        );
    };

    const renderLocalModelsTab = () => {
        return (
            <Card elevation={Elevation.ZERO}>
                <LocalModels
                    modelsProvider={modelsProvider}
                    onModelAdd={(modelPath) => {
                        console.log('添加模型:', modelPath);
                    }}
                />
            </Card>
        );
    };

    return (
        <div className={styles.ModelAdding}>
            <header className={styles.header}>
                <h2>{t('acquire.title')}</h2>
                <Button icon={tasks ? 'arrow-left' : 'download'} onClick={() => showTasks(!tasks)}>
                    {t(tasks ? 'acquire.browse' : 'acquire.tasks')}
                </Button>
            </header>
            {tasks && <><Button icon="video" onClick={() => {setSelectedTabId("video"); showTasks(false)}}>管理视频模型下载</Button><NativeDownloads provider={downloaderProvider} /><Queue downloadsOnly /></>}
            <div hidden={tasks}>
            <Tabs
                id="ModelAddingTabs"
                selectedTabId={selectedTabId}
                onChange={handleTabChange}
                renderActiveTabPanelOnly={true}
            >
                <Tab
                    id="preset"
                    title={t('preset')}
                    panel={renderPresetModelsTab()}
                />
                <Tab id="video" title="视频模型" panel={<VideoStudio manageModels />} />
                <Tab
                    id="civitai"
                    title="Civitai"
                    panel={renderCivitaiTab()}
                />
                <Tab
                    id="huggingface"
                    title="Hugging Face"
                    panel={renderHuggingfaceTab()}
                />
                <Tab
                    id="modelscope"
                    title="ModelScope 魔搭"
                    panel={<Card elevation={Elevation.ZERO}><HuggingfaceModels source="modelscope" /></Card>}
                />
                <Tab
                    id="local"
                    title={t('local')}
                    panel={renderLocalModelsTab()}
                />
            </Tabs>
            </div>
        </div>
    );
};

export default ModelAddingPage;
