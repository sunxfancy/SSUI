const fs = require('node:fs');
const path = require('node:path');
const { resolveConfig, root } = require('./dev_config.cjs');

const base = resolveConfig().SSUI_MODEL_DIR || path.join(root, 'models');
console.log(base);
const seen = new Set();
let total = 0;
let pending = 0;
function scan(file) {
  const stat = fs.statSync(file, { bigint: true });
  const id = stat.dev + ':' + stat.ino;
  if (seen.has(id)) return 0;
  seen.add(id);
  if (stat.isDirectory()) {
    return fs.readdirSync(file).reduce((sum, name) => sum + scan(path.join(file, name)), 0);
  }
  if (file.endsWith('.incomplete')) {
    pending += Number(stat.size);
    return 0;
  }
  return Number(stat.size);
}
const size = bytes => (bytes / 2 ** 30).toFixed(3) + ' GiB';
if (fs.existsSync(base)) {
  for (const name of fs.readdirSync(base).sort()) {
    const bytes = scan(path.join(base, name));
    total += bytes;
    console.log(size(bytes), name);
  }
}
console.log('Total (deduplicated):', size(total), '  Incomplete:', size(pending));
