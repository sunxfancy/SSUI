const fs = require('fs');
const path = require('path');
const os = require('os');
const root = path.resolve(__dirname, '..');
function resolveConfig(env = process.env, repo = root, home = os.homedir()) {
  const configPath = env.SSUI_DEV_CONFIG ? path.resolve(repo, env.SSUI_DEV_CONFIG) : path.join(repo, '.ssui-dev.json');
  if (env.SSUI_DEV_CONFIG && !fs.existsSync(configPath)) throw new Error(`Configuration does not exist: ${configPath}`);
  const machinePath = path.join(home, '.ssui-dev', 'config.json');
  const read = file => fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, 'utf8')) : {};
  const machine = env.SSUI_DEV_CONFIG ? {} : read(machinePath);
  const local = read(configPath);
  const config = { ...machine, ...local };
  const result = { ...env };
  for (const key of ['SSUI_VENV_PATH', 'SSUI_MODEL_DIR', 'TEST_DATA_DIR', 'HF_HOME', 'TORCH_HOME',
    'TRITON_CACHE_DIR', 'HF_MODULES_CACHE', 'TORCHINDUCTOR_CACHE_DIR',
    'FLEX_GEMM_AUTOTUNE_CACHE_PATH', 'MODELSCOPE_CACHE']) {
    const value = env[key] || config[key];
    if (value !== undefined) {
      if (typeof value !== 'string' || !value.trim()) throw new Error(`Invalid path: ${key}`);
      const expanded = value === '~' ? home : /^~[/\\]/.test(value) ? path.join(home, value.slice(2)) : value;
      result[key] = path.resolve(env[key] ? repo : (Object.hasOwn(local, key) ? path.dirname(configPath) : path.dirname(machinePath)), expanded);
    }
  }
  result.SSUI_VENV_PATH ||= path.join(repo, '.venv');
  // Retopology can run in WSL; preserve Linux paths rather than resolving them
  // with the Windows path module. These settings are local machine resources.
  for (const key of ['SSUI_QUADRIFLOW_EXECUTABLE', 'SSUI_QUADRIFLOW_WSL_DISTRO',
    'SSUI_P3SAM_ROOT', 'SSUI_P3SAM_PYTHON', 'SSUI_P3SAM_WSL_DISTRO',
    'SSUI_P3SAM_CHECKPOINT', 'SSUI_SONATA_CHECKPOINT', 'SSUI_P3SAM_BACKEND', 'SSUI_P3SAM_DEVICE', 'SSUI_P3SAM_POINT_NUM',
    'SSUI_P3SAM_PROMPT_NUM', 'SSUI_P3SAM_PROMPT_BATCH', 'SSUI_3D_OUTPUT',
    'SSUI_HOLOPART_ROOT', 'SSUI_HOLOPART_PYTHON', 'SSUI_HOLOPART_WEIGHTS']) {
    const value = env[key] || config[key];
    if (value !== undefined) {
      if (typeof value !== 'string' || !value.trim()) throw new Error(`Invalid setting: ${key}`);
      result[key] = value;
    }
  }
  for (const key of ['SSUI_DIFFRHYTHM_CACHE', 'SSUI_HEARTMULA_CHECKPOINT', 'ACESTEP_CHECKPOINTS_DIR',
    'SSUI_H3_NF4_MODEL_ROOT', 'SSUI_H3_PYTHON', 'SSUI_WAN_MODEL_ROOT',
    'SSUI_WAN21_MODEL_DIR', 'SSUI_COGVIDEO2B_MODEL_DIR', 'SSUI_LTX_PYTHON', 'SSUI_LTX_MODEL_ROOT']) {
    if (config[key]) result[key] ||= config[key];
  }
  // Explicit paths (including WSL) take precedence over managed checkouts.
  const sources = path.join(repo, '.build', 'arm64-sources');
  const site = path.join(sources, 'site');
  if (fs.existsSync(path.join(site, '.ssui-requirements'))) {
    for (const key of ['SSUI_ACE_STEP_DEPS', 'SSUI_DIFFRHYTHM_DEPS', 'SSUI_HEARTMULA_DEPS', 'SSUI_H3_DEPS']) {
      result[key] ||= config[key] || site;
    }
    const espeak = path.join(result.SSUI_DIFFRHYTHM_DEPS, 'espeakng_loader');
    result.PHONEMIZER_ESPEAK_LIBRARY ||= path.join(espeak, 'espeak-ng.dll');
    result.ESPEAK_DATA_PATH ||= path.join(espeak, 'espeak-ng-data');
  }
  for (const [key, folder] of Object.entries({
    SSUI_P3SAM_ROOT: 'Hunyuan3D-Part/P3-SAM',
    SSUI_HOLOPART_ROOT: 'HoloPart',
    SSUI_H3_DIFFSYNTH_ROOT: 'DiffSynth-Studio',
    SSUI_ACE_STEP_SOURCE: 'ACE-Step-1.5',
    SSUI_HEARTMULA_SOURCE: 'heartlib',
    SSUI_DIFFRHYTHM_SOURCE: 'DiffRhythm',
  })) {
    const managed = path.join(sources, folder);
    if (config[key]) result[key] ||= config[key];
    if (fs.existsSync(managed)) result[key] ||= managed;
  }
  // Resolve source imports against this checkout even with a shared environment.
  const extra = config.SSUI_EXTRA_PYTHON_PATHS ?? [];
  if (!Array.isArray(extra) || extra.some(p => typeof p !== 'string' || !p.trim())) {
    throw new Error('SSUI_EXTRA_PYTHON_PATHS must be an array of paths');
  }
  const base = path.dirname(Object.hasOwn(local, 'SSUI_EXTRA_PYTHON_PATHS') ? configPath : machinePath);
  // Native wheels in the configured profile may target a different Python ABI.
  const profilePaths = env.SSUI_VENV_PATH ? [] : extra.map(p => path.resolve(base, p));
  result.PYTHONPATH = [repo, env.PYTHONPATH, ...profilePaths]
    .filter(Boolean).join(path.delimiter);
  result.VIRTUAL_ENV = result.SSUI_VENV_PATH;
  result.PATH = [path.join(result.SSUI_VENV_PATH, process.platform === 'win32' ? 'Scripts' : 'bin'), env.PATH || ''].join(path.delimiter);
  return result;
}
function executable(name, env) {
  return path.join(env.SSUI_VENV_PATH, process.platform === 'win32' ? 'Scripts' : 'bin',
    process.platform === 'win32' && !path.extname(name) ? `${name}.exe` : name);
}
module.exports = { resolveConfig, executable, root };
if (require.main === module) {
  const env = resolveConfig();
  console.log(JSON.stringify(Object.fromEntries(['SSUI_VENV_PATH', 'SSUI_MODEL_DIR', 'TEST_DATA_DIR', 'HF_HOME', 'TORCH_HOME'].map(key => [key, env[key] || null])), null, 2));
}
