import { useEffect, useState } from 'react';
import { open, save } from '@tauri-apps/plugin-dialog';
import { readTextFile, writeTextFile } from '@tauri-apps/plugin-fs';
import {
  api,
  asImage,
  dataset,
  defaults,
  filename,
  guide,
  image,
  parseConfig,
  Config,
  Guide,
  State,
  Preset,
} from './studio';
import { Library } from './StudioLibrary';
import './studio.css';

type Props = {
  training?: boolean;
  file?: string;
  preset?: Preset;
  generate: (p: Preset) => void;
  acquire: () => void;
  openFile: (path: string) => Promise<void> | void;
};
type Row = { path: string; weight: number };
const filter = [{ name: 'LoRA training', extensions: ['loratrain'] }];
const phases: Record<string, string> = {
  loading: '载入模型',
  finishing: '正在释放显存',
  training: '训练中',
  paused: '已暂停',
  interrupted: '已中断',
  preview: '生成预览',
  sampling: '采样中',
  done: '已完成',
  error: '失败',
  cancelled: '已取消',
  sending: '准备图片',
};
function Thumb({ path }: { path: string }) {
  const [src, set] = useState('');
  useEffect(() => {
    let live = true;
    image(path)
      .then((v) => live && set(v))
      .catch(() => live && set(''));
    return () => {
      live = false;
    };
  }, [path]);
  return <img src={src || undefined} alt={path.startsWith('data:') ? '导入图片' : filename(path)} />;
}
export function Studio({ training, file = '', preset, generate, acquire, openFile }: Props) {
  const [c, set] = useState<Config>({
    ...defaults,
    steps: training ? 100 : 12,
    base: preset?.base || '',
    family: preset?.family || 'SD1',
  });
  const [candidate, target] = useState('');
  const [path, setPath] = useState(file),
    [message, msg] = useState(''),
    [batch, tag] = useState('');
  const [prompt, positive] = useState(preset?.trigger || ''),
    [negative, neg] = useState('');
  const [size, resize] = useState({ width: 512, height: 512, cfg: 7 });
  const [loras, stack] = useState<Row[]>(preset ? [{ path: preset.path, weight: 1 }] : []);
  const [guides, update] = useState<Guide[]>([]);
  const [state, show] = useState<State>({ phase: '' }),
    [id, select] = useState('');
  const [busy, lock] = useState(false);
  const [library, browse] = useState(false);
  const historyKey = 'studio.history.' + (path || (training ? 'training' : 'generation'));
  type Entry = { id: string; label: string; base: string; family: string; trigger: string };
  const [history, record] = useState<Entry[]>([]);
  const [selected, inspect] = useState<Entry>();
  useEffect(() => {
    record(JSON.parse(localStorage.getItem(historyKey) || '[]'));
  }, [historyKey]);
  function attempt(fn: () => Promise<void>) {
    msg('');
    fn().catch((e) => msg(String(e)));
  }
  useEffect(() => {
    if (file)
      attempt(async () => {
        const parsed = parseConfig(await readTextFile(file));
        set(parsed);
        const last: Entry | undefined = JSON.parse(localStorage.getItem('studio.history.' + file) || '[]')[0];
        if (last) {
          select(last.id);
          inspect(last);
          lock(true);
        }
      });
  }, [file]);
  useEffect(() => {
    if (!id) return;
    let live = true,
      timer = 0;
    async function poll() {
      try {
        const next = await api<State>('studio/jobs/' + id);
        if (!live) return;
        show(next);
        if (['done', 'cancelled', 'error', 'interrupted'].includes(next.phase)) {
          lock(false);
          return;
        }
        timer = window.setTimeout(poll, 800);
      } catch (e) {
        if (live) {
          lock(false);
          select('');
          msg(String(e));
        }
      }
    }
    poll();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [id]);
  const change = (patch: Partial<Config>) => set((old) => ({ ...old, ...patch }));
  const patch = (i: number, x: Partial<Guide>) =>
    update((old) => old.map((g, j) => (i === j ? { ...g, ...x } : g)));
  const number = (label: string, value: number, onChange: (n: number) => void, step = 1) => (
    <label>
      {label}
      <input
        type="number"
        step={step}
        aria-label={label}
        value={value}
        onChange={(e) => onChange(+e.target.value)}
      />
    </label>
  );
  const field = (label: string, value: string, onChange: (v: string) => void, dir = false, both = false) => (
    <label className="wide">
      {label}
      <span className="line">
        <input aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} />
        {(both ? [false, true] : [dir]).map((directory) => (
          <button
            key={String(directory)}
            onClick={() =>
              attempt(async () => {
                const p = await open({ directory });
                if (p) onChange(p);
              })
            }
          >
            {directory ? '目录' : '浏览'}
          </button>
        ))}
      </span>
    </label>
  );
  async function saveConfig(copy = false) {
    const p =
      (!copy && (path || candidate)) || (await save({ defaultPath: c.name + '.loratrain', filters: filter }));
    if (!p) return;
    if (!p.toLowerCase().endsWith('.loratrain')) throw Error('请使用 .loratrain 扩展名');
    await writeTextFile(p, JSON.stringify(c, null, 2), { createNew: !copy && !path && !!candidate });
    if (!path && selected) {
      localStorage.setItem('studio.history.' + p, JSON.stringify([selected]));
    }
    setPath(p);
    msg('已保存 ' + p);
  }
  async function submit(resume?: { job: string; step: number }) {
    lock(true);
    show({ phase: 'sending' });
    select('');
    try {
      const body = training
        ? {
            ...c,
            samples: undefined,
            resume,
            mode: 'train',
            images: await Promise.all(
              c.samples.map(async (s) => ({ image: await image(s.path), caption: s.caption })),
            ),
          }
        : {
            family: c.family,
            base: c.base,
            steps: c.steps,
            seed: c.seed,
            prompt,
            negative,
            ...size,
            loras,
            guides: await Promise.all(
              guides.map(async (g) => ({ ...g, edges: '', image: g.image || (await image(g.source)) })),
            ),
          };
      const key = await api<string>('studio/jobs', body);
      const entry = {
        id: key,
        label: new Date().toLocaleString() + ' · ' + (training ? c.name : prompt.slice(0, 24)),
        base: c.base,
        family: c.family,
        trigger: c.trigger,
      };
      select(key);
      inspect(entry);
      const entries = [entry, ...history].slice(0, 50);
      record(entries);
      localStorage.setItem(historyKey, JSON.stringify(entries));
    } catch (e) {
      lock(false);
      show({ phase: '' });
      throw e;
    }
  }
  const useWeight = (p: string) =>
    generate({
      path: p,
      base: selected?.base || c.base,
      family: selected?.family || c.family,
      trigger: selected?.trigger || c.trigger,
    });
  const losses = state.losses || [],
    max = losses.reduce((a, b) => Math.max(a, b), 0.001);
  const addWord = (s: string) =>
    positive((old) => [...new Set([...old.split(',').map((t) => t.trim()), s].filter(Boolean))].join(', '));
  const action = (cmd: string) =>
    attempt(async () => {
      await api('studio/jobs/' + id + '/' + cmd, {});
    });
  const [canvasFile, setCanvasFile] = useState('');
  function canvas(i: number) {
    const frames = Array.from(document.querySelectorAll('iframe')).filter((f) =>
      /\/canvas\//i.test(new URL(f.src, window.location.href).pathname),
    );
    const frame = frames.find(
      (f) =>
        f.contentWindow &&
        (!canvasFile ||
          new URL(f.src).searchParams.get('path') === canvasFile.replace(/\\/g, '/') ||
          new URL(f.src).searchParams.get('path') === canvasFile),
    );
    if (!frame) {
      msg('请先打开画布文件');
      return;
    }
    const origin = new URL(frame.src).origin;
    function receive(e: MessageEvent) {
      if (e.source !== frame?.contentWindow || e.origin !== origin || e.data?.type !== 'ssui-studio-layer')
        return;
      patch(i, { image: e.data.image, source: '画布 · 当前图层', edges: '' });
      clearTimeout(timeout);
      window.removeEventListener('message', receive);
    }
    const timeout = setTimeout(() => {
      window.removeEventListener('message', receive);
      msg('画布未响应，请检查图层');
    }, 3000);
    window.addEventListener('message', receive);
    frame.contentWindow?.postMessage({ type: 'ssui-studio-export' }, origin);
  }
  return (
    <div className="studio">
      <header>
        <div>
          <small>SSUI / {training ? 'TRAINING' : 'IMAGE'}</small>
          <h2>{training ? 'LoRA 训练中心' : '图像生成'}</h2>
        </div>
        {training && (
          <>
            <button
              onClick={() =>
                attempt(async () => {
                  const p = await open({ filters: filter });
                  if (p) openFile(p);
                })
              }
            >
              打开配置
            </button>
            <button onClick={() => attempt(() => saveConfig(true))}>另存为</button>
            <button onClick={() => attempt(() => saveConfig())}>保存配置</button>
          </>
        )}
        <button onClick={() => browse(!library)}>{library ? '收起模型库' : '模型库'}</button>
        <button className="primary" disabled={busy} onClick={() => attempt(() => submit())}>
          {training ? '开始训练' : '生成图像'}
        </button>
      </header>
      {message && (
        <div role="alert" onClick={() => msg('')}>
          {message}
        </div>
      )}
      {library && (
        <Library
          family={c.family}
          acquire={acquire}
          word={addWord}
          training={!!training}
          choose={(kind, p) => {
            if (kind === 'base') change({ base: p });
            else if (kind === 'lora') stack([...loras, { path: p, weight: 1 }]);
            else update([...guides, { ...guide(kind), path: p }]);
          }}
        />
      )}
      <main>
        <div>
          <section>
            <h3>模型与参数</h3>
            {training &&
              (path ? (
                <div className="line">
                  <small>{path}</small>
                  <button
                    disabled={busy}
                    onClick={() =>
                      attempt(async () => {
                        set(parseConfig(await readTextFile(path)));
                        msg('已重新载入');
                      })
                    }
                  >
                    重新载入
                  </button>
                </div>
              ) : (
                <label>
                  配置文件
                  <input
                    aria-label="配置文件"
                    placeholder="保存时选择位置，或输入新文件的完整路径 .loratrain"
                    value={candidate}
                    onChange={(e) => target(e.target.value)}
                  />
                  {candidate && (
                    <button
                      onClick={() =>
                        attempt(async () => {
                          if (!/\.loratrain$/i.test(candidate)) throw Error('请选择 .loratrain 配置文件');
                          await openFile(candidate);
                        })
                      }
                    >
                      载入已有配置
                    </button>
                  )}
                </label>
              ))}
            <div className="fields">
              <label>
                架构
                <select value={c.family} onChange={(e) => change({ family: e.target.value })}>
                  <option>SD1</option>
                  <option>SDXL</option>
                </select>
              </label>
              {number('随机种子', c.seed, (seed) => change({ seed }))}
              {number(training ? '训练步数' : '采样步数', c.steps, (steps) => change({ steps }))}
              {field('底模路径', c.base, (base) => change({ base }))}
              {training ? (
                <>
                  <label>
                    输出名称
                    <input value={c.name} onChange={(e) => change({ name: e.target.value })} />
                  </label>
                  <label>
                    触发词
                    <input value={c.trigger} onChange={(e) => change({ trigger: e.target.value })} />
                  </label>
                  {number('秩 Rank', c.rank, (rank) => change({ rank }))}
                  {number('分辨率', c.resolution, (resolution) => change({ resolution }), 64)}
                  {number('学习率', c.lr, (lr) => change({ lr }), 0.00001)}
                  {number('每 N 步保存 · 0 关闭', c.interval, (interval) => change({ interval }))}
                  {number('指定步暂停 · 0 关闭', c.pause_at, (pause_at) => change({ pause_at }))}
                </>
              ) : (
                <>
                  {number('宽度', size.width, (width) => resize({ ...size, width }), 64)}
                  {number('高度', size.height, (height) => resize({ ...size, height }), 64)}
                  {number('CFG', size.cfg, (cfg) => resize({ ...size, cfg }), 0.5)}
                  <label className="wide">
                    正向提示词
                    <textarea
                      aria-label="正向提示词"
                      value={prompt}
                      onChange={(e) => positive(e.target.value)}
                    />
                  </label>
                  <label className="wide">
                    反向提示词
                    <textarea value={negative} onChange={(e) => neg(e.target.value)} />
                  </label>
                </>
              )}
            </div>
          </section>
          {training ? (
            <section
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                const files = Array.from(e.dataTransfer.files).filter((f) => f.type.startsWith('image/'));
                attempt(async () =>
                  change({
                    samples: [
                      ...c.samples,
                      ...(await Promise.all(
                        files.map(async (f) => ({ path: await asImage(f), caption: '' })),
                      )),
                    ],
                  }),
                );
              }}
            >
              <h3>数据集 · {c.samples.length} 张</h3>
              {field('数据集目录', c.directory, (directory) => change({ directory }), true)}
              <div className="line">
                <button onClick={() => attempt(async () => change({ samples: await dataset(c.directory) }))}>
                  读取数据集
                </button>
                <small>或拖入图片 · 标注仅写入配置</small>
              </div>
              <div className="line">
                <input placeholder="统一标签" value={batch} onChange={(e) => tag(e.target.value)} />
                <button
                  onClick={() =>
                    change({
                      samples: c.samples.map((s) => ({
                        ...s,
                        caption: [s.caption, batch.trim()].filter(Boolean).join(', '),
                      })),
                    })
                  }
                >
                  批量追加
                </button>
              </div>
              {c.samples.map((s, i) => (
                <div key={i} className="line">
                  <Thumb path={s.path} />
                  <textarea
                    aria-label={'标注 ' + (i + 1)}
                    value={s.caption}
                    onChange={(e) =>
                      change({
                        samples: c.samples.map((v, j) => (i === j ? { ...v, caption: e.target.value } : v)),
                      })
                    }
                  />
                  <button onClick={() => change({ samples: c.samples.filter((_, j) => j !== i) })}>
                    移除
                  </button>
                </div>
              ))}
            </section>
          ) : (
            <>
              <section>
                <h3>LoRA · {loras.length}</h3>
                {loras.map((l, i) => (
                  <div key={i} className="line">
                    {field('LoRA 路径', l.path, (path) =>
                      stack(loras.map((a, j) => (i === j ? { ...a, path } : a))),
                    )}
                    {number(
                      '权重',
                      l.weight,
                      (weight) => stack(loras.map((a, j) => (i === j ? { ...a, weight } : a))),
                      0.05,
                    )}
                    <button onClick={() => stack(loras.filter((_, j) => i !== j))}>移除</button>
                  </div>
                ))}
                <button onClick={() => stack([...loras, { path: '', weight: 1 }])}>+ LoRA</button>
              </section>
              <section>
                <h3>结构与参考</h3>
                <details>
                  <summary>从画布导入</summary>
                  {field('画布文件', canvasFile, setCanvasFile)}
                  <button
                    onClick={() =>
                      attempt(async () => {
                        if (!/\.canvas$/i.test(canvasFile)) throw Error('请选择 .canvas 文件');
                        await openFile(canvasFile);
                      })
                    }
                  >
                    打开画布
                  </button>
                  <small>
                    打开画布并选择图层后，返回此页点击「画布当前图层」。留空使用第一个已打开的画布。
                  </small>
                </details>
                <div className="line">
                  {['ControlNet', 'IP'].map((k) => (
                    <button key={k} onClick={() => update([...guides, guide(k)])}>
                      + {k}
                    </button>
                  ))}
                  <button onClick={acquire}>下载模型</button>
                </div>
                {guides.map((g, i) => (
                  <article key={i}>
                    <div className="fields">
                      {field(
                        g.kind + ' 模型',
                        g.path,
                        (path) => patch(i, { path }),
                        false,
                        g.kind === 'ControlNet',
                      )}
                      {g.kind === 'IP' &&
                        field('视觉编码器', g.encoder, (encoder) => patch(i, { encoder }), true)}
                      {field(g.kind + ' 参考图', g.source, (source) =>
                        patch(i, { source, image: '', edges: '' }),
                      )}
                      {number('强度', g.weight, (weight) => patch(i, { weight }), 0.05)}
                      {number('开始比例', g.begin, (begin) => patch(i, { begin }), 0.05)}
                      {number('结束比例', g.end, (end) => patch(i, { end }), 0.05)}
                    </div>
                    <div className="line">
                      <button onClick={() => canvas(i)}>画布当前图层</button>
                      {g.kind === 'ControlNet' && (
                        <>
                          <select
                            value={g.preprocess}
                            onChange={(e) => patch(i, { preprocess: e.target.value, edges: '' })}
                          >
                            <option value="none">原图</option>
                            <option value="canny">Canny</option>
                          </select>
                          <button
                            disabled={g.preprocess !== 'canny'}
                            onClick={() =>
                              attempt(async () =>
                                patch(i, {
                                  edges: await api<string>('studio/edges', {
                                    image: g.image || (await image(g.source)),
                                  }),
                                }),
                              )
                            }
                          >
                            预览边缘
                          </button>
                        </>
                      )}
                      <button onClick={() => update(guides.filter((_, j) => i !== j))}>移除</button>
                    </div>
                    {g.source && <Thumb path={g.image || g.source} />}
                    {g.edges && <img alt="Canny" src={g.edges} />}
                  </article>
                ))}
              </section>
            </>
          )}
        </div>
        <div>
          <section>
            <h3>
              {training ? '训练监控' : '生成预览'} · {phases[state.phase] || '就绪'}
            </h3>
            {state.error && <p role="alert">{state.error}</p>}
            {training && busy && (
              <div className="line">
                <button disabled={!id} onClick={() => action(state.phase === 'paused' ? 'resume' : 'pause')}>
                  {state.phase === 'paused' ? '继续' : '暂停'}
                </button>
                <button
                  disabled={!id || ['preview', 'finishing'].includes(state.phase)}
                  onClick={() => action('suspend')}
                >
                  保存并中断
                </button>
                <button disabled={!id} onClick={() => action('cancel')}>
                  停止
                </button>
              </div>
            )}
            {losses.length > 0 && (
              <>
                <progress value={state.step} max={Math.max(c.steps, state.step || 0)} />
                <p>
                  {state.step} 步 · 损失 {losses[losses.length - 1].toFixed(5)}
                </p>
                <small>
                  显存 {state.memory} MiB · 剩余约 {state.eta} 秒
                </small>
                <svg viewBox="0 0 300 84">
                  <polyline
                    fill="none"
                    stroke="#087d72"
                    strokeWidth="2"
                    points={losses
                      .map((v, i) =>
                        i % Math.ceil(losses.length / 600) === 0
                          ? [(i * 300) / Math.max(losses.length - 1, 1), 82 - (v / max) * 80].join(',')
                          : '',
                      )
                      .join(' ')}
                  />
                </svg>
              </>
            )}
            {training &&
              state.resumeSteps?.map((step) => (
                <button
                  key={step}
                  className="primary"
                  disabled={busy}
                  onClick={() => attempt(() => submit({ job: id, step }))}
                >
                  从第 {step} 步续训
                </button>
              ))}
            {state.checkpoints?.map((p) => (
              <button key={p} title={p} onClick={() => useWeight(p)}>
                {filename(p)} ↗
              </button>
            ))}
            {state.preview ? (
              <div className="result">
                <img src={state.preview} alt="结果" />
                <small>{state.path}</small>
                {training && (
                  <button className="primary" onClick={() => useWeight(state.path!)}>
                    用于生成
                  </button>
                )}
              </div>
            ) : (
              <div className="empty">{busy ? '正在运行…' : '运行后在此查看结果'}</div>
            )}
          </section>
          <section>
            <h3>运行历史</h3>
            {history.map((h) => (
              <button
                className="entry"
                key={h.id}
                disabled={busy || id === h.id}
                onClick={() => {
                  show({ phase: 'loading' });
                  inspect(h);
                  select(h.id);
                  lock(true);
                }}
              >
                {h.label}
              </button>
            ))}
          </section>
        </div>
      </main>
    </div>
  );
}
