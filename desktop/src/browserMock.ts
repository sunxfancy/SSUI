// Only loaded by the browser shell. Functional tabs still use the real HTTP APIs.
import { mockIPC } from '@tauri-apps/api/mocks';
import workflows from '../src-tauri/workflow/data.json';

const files = import.meta.glob('../../examples/basic/*.{py,flow,yaml}', { query: '?raw' });
mockIPC((command, args) => {
    const { path, paths } = args as { path?: string; paths?: string[] } ?? {};
    switch (command) {
        case 'get_dev_root': return '.';
        case 'plugin:dialog|open': return 'examples/basic';
        case 'plugin:path|join': return paths?.join('/');
        case 'plugin:path|basename': return path?.split('/').pop();
        case 'plugin:path|resolve_directory': return path;
        case 'plugin:fs|read_text_file':
            if (path === 'workflow/data.json') return new TextEncoder().encode(JSON.stringify(workflows));
            break;
        case 'plugin:fs|read_dir':
            return Object.keys(files).map(file => ({ name: file.split('/').pop(), isDirectory: false }));
    }
    throw new Error(`此操作需要 Tauri 桌面模式: ${command}`);
});
