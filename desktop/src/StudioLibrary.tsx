import { useEffect, useState } from 'react';
import { api } from './studio';
type Model = {
  path: string;
  name: string;
  base_model: string;
  tags: string[];
  preview?: string;
  triggers?: string[];
  rank?: string;
  tagsInfo?: string[];
};
function kind(m: Model) {
  const tags = m.tags.join(' ').toLowerCase();
  return /lora/.test(tags)
    ? 'lora'
    : /control/.test(tags)
      ? 'ControlNet'
      : /ip[-_ ]?adapter/.test(tags)
        ? 'IP'
        : 'base';
}
function stored(k: string): string[] {
  return JSON.parse(localStorage.getItem(k) || '[]');
}
export function Library({
  family,
  training,
  choose,
  word,
  acquire,
}: {
  family: string;
  training: boolean;
  choose: (k: string, p: string) => void;
  word: (s: string) => void;
  acquire: () => void;
}) {
  const [models, set] = useState<Model[]>([]),
    [query, search] = useState(''),
    [filter, select] = useState('全部');
  const [favorites, fav] = useState(() => stored('studio.favorites')),
    [recent, used] = useState(() => stored('studio.recent'));
  const [error, msg] = useState('');
  function load() {
    api<Model[]>('available_models')
      .then(async (rows) => {
        set(rows);
        const results = await Promise.all(
          rows.map(async (m) => {
            if (!m.path) return m;
            const info = await api<Model>('adapter-info?path=' + encodeURIComponent(m.path)).catch(
              () => null,
            );
            return info
              ? { ...m, preview: info.preview, triggers: info.triggers, rank: info.rank, tagsInfo: info.tags }
              : m;
          }),
        );
        set(results);
      })
      .catch((e) => msg(String(e)));
  }
  useEffect(load, []);
  const matches = models.filter(
    (m) =>
      (!training || kind(m) === 'base' || (family === 'Wan22_A14B' && m.base_model?.startsWith('Wan2.2-A14B-'))) &&
      (filter === '全部' ||
        filter === kind(m) ||
        (filter === '收藏' && favorites.includes(m.path)) ||
        (filter === '最近' && recent.includes(m.path))) &&
      [m.name, m.path, m.base_model, ...m.tags, ...(m.triggers || [])]
        .join(' ')
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  if (filter === '最近') matches.sort((a, b) => recent.indexOf(a.path) - recent.indexOf(b.path));
  return (
    <section>
      <div className="line">
        <input placeholder="搜索模型、标签或触发词" value={query} onChange={(e) => search(e.target.value)} />
        <select value={filter} onChange={(e) => select(e.target.value)}>
          {['全部', '收藏', '最近', 'base', 'lora', 'ControlNet', 'IP'].map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
        <button onClick={load}>刷新</button>
        <button onClick={acquire}>下载模型</button>
      </div>
      <div className="cards">
        {error || (!matches.length && '没有匹配模型，可下载或手动选择本地路径')}
        {matches.map((m) => {
          const active = favorites.includes(m.path);
          const mismatch =
            ['sd-1', 'sdxl'].includes(m.base_model) && m.base_model !== (family === 'SD1' ? 'sd-1' : 'sdxl');
          return (
            <article key={m.path} title={m.path}>
              {m.preview ? <img src={m.preview} alt={m.name} /> : <div className="empty">{kind(m)}</div>}
              <strong>{m.name}</strong>
              <small>
                {m.base_model} {m.rank && 'Rank ' + m.rank}
              </small>
              <button
                onClick={() => {
                  const next = active ? favorites.filter((p) => p !== m.path) : [...favorites, m.path];
                  fav(next);
                  localStorage.setItem('studio.favorites', JSON.stringify(next));
                }}
              >
                {active ? '★' : '☆'}
              </button>
              {m.base_model?.startsWith('Wan2.2-A14B-') ? (
                <button onClick={() => navigator.clipboard.writeText(m.path)}>双专家 · 复制路径</button>
              ) : <button
                disabled={mismatch}
                onClick={() => {
                  choose(kind(m), m.path);
                  const next = [m.path, ...recent.filter((p) => p !== m.path)].slice(0, 30);
                  used(next);
                  localStorage.setItem('studio.recent', JSON.stringify(next));
                }}
              >
                {mismatch ? '架构不符' : '使用'}
              </button>}
              {m.triggers?.map((t) => (
                <button key={t} onClick={() => word(t)}>
                  + {t}
                </button>
              ))}
              <small>{m.tagsInfo?.join(' · ')}</small>
            </article>
          );
        })}
      </div>
    </section>
  );
}
