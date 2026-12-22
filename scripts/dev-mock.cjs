// Tauri inherits the flag in its beforeDevCommand (desktop Vite).
const concurrently = require('concurrently');
process.env.VITE_SSUI_MOCK = '1';

const commands = [
    { name: 'mock', command: 'yarn dev:mock:server' },
    { name: 'ui', command: 'yarn dev:functional_ui' },
];
if (process.argv.includes('--web')) {
    process.env.VITE_SSUI_WEB = '1';
    commands.push({ name: 'desktop', command: 'yarn workspace ssui-desktop dev' });
} else {
    commands.push({ name: 'desktop', command: 'yarn workspace ssui-desktop tauri dev' });
}
const { result } = concurrently(commands, { killOthers: ['success', 'failure'], successCondition: 'first' });
result.catch(() => { process.exitCode = 1; });
