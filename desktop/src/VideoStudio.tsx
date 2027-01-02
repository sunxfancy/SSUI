import {useEffect, useRef, useState} from 'react'
import {save} from '@tauri-apps/plugin-dialog'
import {writeFile} from '@tauri-apps/plugin-fs'
import {openUrl} from '@tauri-apps/plugin-opener'
import {api, asImage} from './studio'
import {getApiBaseUrl} from './services/apiBase'
import './videoStudio.css'

type Asset = {name:string; path:string; repository:string; status:string; size:number; partial:number}
type Transfer = {phase:string; name?:string; speed?:number; host?:string; error?:string; bytes?:number; total?:number}
type Model = {id:string; label:string; directory:string; modes:string; files:Asset[]; ready:boolean; size:number;
  remaining:number; free:number; fps:number; vram:number; gated:boolean; issue:string; task?:Transfer}
type Job = {id:string; model:string; prompt:string; negative:string; seed:number; width:number; height:number;
  steps:number; frames:number; warning?:string; step?:number; eta?:number; created:number; phase:string; error?:string}
const base = 'studio/video/'
const url = (id:string) => getApiBaseUrl() + '/api/' + base + 'jobs/' + id + '/video'
const units = (n:number) => n >= 1e9 ? (n/1e9).toFixed(2)+' GB' : n >= 1e6 ? (n/1e6).toFixed(1)+' MB' : Math.ceil(n/1000)+' KB'
const time = (s:number) => s >= 60 ? Math.floor(s/60)+' 分 '+Math.floor(s%60)+' 秒' : Math.ceil(s)+' 秒'
const phases:Record<string,string> = {loading:'加载模型', sampling:'生成中', encoding:'编码中', cancelled:'已取消',
  queued:'排队中',error:'失败',done:'已完成',downloading:'下载中',paused:'已暂停',verifying:'校验中',incomplete:'需要修复',
  missing:'缺失',invalid:'需修复',verified:'校验通过',present:'已存在'}
const busy = (m:Model) => ['queued','downloading','verifying'].includes(m.task?.phase || '')
const running = (j:Job) => ['loading','sampling','encoding'].includes(j.phase)
const label = (m:Model) => busy(m) || ['error','paused'].includes(m.task?.phase||'') ? phases[m.task!.phase]
  : m.ready ? m.issue ? '缺运行环境' : m.files.every(f=>f.status==='verified') ? '校验通过' : '文件齐全'
  : m.gated ? '需授权' : m.files.some(f=>f.partial) ? '可续传' : '待下载'

function TransferBar({model:m}:{model:Model}) {
  const t=m.task
  const percent=Math.min(100,100*(m.size-m.remaining)/m.size)
  return <div className="vs-transfer">
    <div className="vs-row"><strong>{label(m)}</strong><span>{percent.toFixed(1)}% · {units(m.size-m.remaining)} / {units(m.size)}</span></div>
    <progress max={100} value={t?.phase==='verifying'?undefined:percent}/>
    {t && busy(m) && <small>{t.name} {t.host} {t.speed ? units(t.speed)+'/s · 预计 '+time(m.remaining/t.speed) : ''}</small>}
    {t?.error && <p role="alert">{t.error}</p>}
  </div>
}

function Frame({name,value,change,fail}:{name:string; value:string; change:(v:string)=>void; fail:(e:string)=>void}) {
  return <div className="vs-frame">
    <label>{value ? <img src={value} alt={name}/> : <span>＋ {name}</span>}
      <input type="file" aria-label={name} accept="image/png,image/jpeg,image/webp" onChange={async e=>{
        const file=e.target.files?.[0]; e.target.value=''
        if(!file)return
        if(file.size>16*1024*1024)return fail('请选择 16 MB 以内的首尾帧')
        try {change(await asImage(file))}catch{fail('无法读取图片')}
      }}/>
    </label>
    {value && <button onClick={()=>change('')} aria-label={'移除'+name}>×</button>}
  </div>
}

export function VideoStudio({manageModels=false}:{manageModels?:boolean}){
  const [models,setModels]=useState<Model[]>([])
  const [history,setHistory]=useState<Job[]>([])
  const [library,setLibrary]=useState(manageModels)
  const [key,setKey]=useState('wan22')
  const [mode,setMode]=useState('t')
  const [selected,select]=useState('')
  const [error,fail]=useState('')
  const [offline,connection]=useState('')
  const [source,setSource]=useState('global')
  const [query,search]=useState('')
  const [prompt,setPrompt]=useState('')
  const [negative,setNegative]=useState('')
  const [first,setFirst]=useState('')
  const [last,setLast]=useState('')
  const [seed,setSeed]=useState(42)
  const [size,setSize]=useState('832x480')
  const [frames,setFrames]=useState(33)
  const [steps,setSteps]=useState(30)
  const [quantization,setQuant]=useState('none')
  const [offload,setOffload]=useState(true)
  const [tiled,setTiled]=useState(true)
  const [playable,canCapture]=useState('')
  const [sending,setSending]=useState(false)
  const [tick,refresh]=useState(0)
  const player=useRef<HTMLVideoElement>(null)
  const model=models.find(m=>m.id===key)
  const current=history.find(j=>j.id===selected) || history[0]
  const active=history.find(running)
  const transfer=models.find(x=>busy(x)&&x.task?.phase!=='queued')
  const h3=key==='h3',ltx=key.startsWith('ltx'),cog=key.startsWith('cog')
  const tail=['wan14i','a14i','h3'].includes(key)
  const stride=h3?17:ltx||key==='cog5'?8:4
  const sizes=h3?['1344x768','768x1344']:ltx?['768x512','512x768']:cog?['720x480','480x720','256x256']:['512x288','832x480','480x832','256x256']
  function preset(k:string,fast:boolean){
    const high=k==='h3', l=k.startsWith('ltx'), c=k.startsWith('cog')
    setSize(high?'1344x768':l?'768x512':c?'720x480':fast?'512x288':'832x480')
    setFrames(high?fast?22:56:fast?17:33)
    setSteps(k==='ltxt'?8:high?fast?4:20:fast?12:30)
  }
  function choose(m:Model){
    setKey(m.id);setMode(m.modes.includes(mode)?mode:m.modes[0]);setLast('')
    setOffload(m.id!=='cog5');setQuant(m.id==='h3'?'nf4':'none');preset(m.id,false);fail('')
  }
  useEffect(()=>{
    let live=true, timer:number
    async function poll(){
      let wait=5000
      try{
        const [ms,js]=await Promise.all([api<Model[]>(base+'models'),api<Job[]>(base+'jobs')])
        if(!live)return
        setModels(ms);setHistory(js);connection('')
        if(ms.some(busy)||js.some(running))wait=1300
      }catch(e){if(live)connection('无法连接视频服务，请检查本地服务器。'+String(e))}
      if(live)timer=window.setTimeout(poll,wait)
    }
    void poll()
    return ()=>{live=false;window.clearTimeout(timer)}
  },[tick])
  async function act(fn:()=>Promise<void>){
    fail('');setSending(true)
    try{await fn();refresh(v=>v+1)}catch(e){fail(String(e))}finally{setSending(false)}
  }
  function manage(action:string){
    void act(async()=>{await api(base+'models/'+key+'/'+action+'?source='+source,{})})
  }
  function generate(){
    const [width,height]=size.split('x').map(Number)
    void act(async()=>{select(await api<string>(base+'jobs',{model:key,mode,prompt,negative,seed,width,height,steps,
      frames,quantization,offload,tiled,first:mode==='i'?first:'',last:mode==='i'&&tail?last:''}))})
  }
  async function download(j:Job){
    const name='ssui-'+j.id.slice(0,8)+'.mp4'
    if('__TAURI_INTERNALS__' in window){
      const dest=await save({defaultPath:name,filters:[{name:'MP4',extensions:['mp4']}]})
      if(!dest)return
      const res=await fetch(url(j.id))
      if(!res.ok)throw Error('导出失败')
      await writeFile(dest,new Uint8Array(await res.arrayBuffer()))
    }else{
      const a=document.createElement('a');a.href=url(j.id)+'?download=true';a.download=name;a.click()
    }
  }
  function capture(){
    const v=player.current
    if(!v?.videoWidth||v.readyState<2)return fail('请先等待视频加载')
    const canvas=document.createElement('canvas');canvas.width=v.videoWidth;canvas.height=v.videoHeight
    try{
      canvas.getContext('2d')!.drawImage(v,0,0)
      setFirst(canvas.toDataURL('image/png'))
      if(!model?.modes.includes('i'))choose(models.find(m=>m.id==='wan22')!)
      setLast('');setMode('i');fail('')
    }catch{fail('当前视频无法提取画面')}
  }
  if(!model)return <div className="vs">{offline||'正在读取视频模型…'} <button onClick={()=>refresh(v=>v+1)}>重试</button></div>
  const m=model
  return <div className="vs">
    <header><h2>视频工作室</h2><button aria-pressed={!library} onClick={()=>setLibrary(false)}>生成</button>
      <button aria-pressed={library} onClick={()=>setLibrary(true)}>模型管理 · {models.filter(a=>a.ready&&!a.issue).length}/{models.length}</button>
      {transfer&&<button onClick={()=>{choose(transfer);setLibrary(true)}}>{transfer.label} · {label(transfer)}</button>}
    </header>
    {(error||offline)&&<p role="alert">{error||offline}</p>}
    {library?<div className="vs-grid">
      <section><input aria-label="搜索模型" placeholder="搜索模型名称" value={query} onChange={e=>search(e.target.value)}/>
        {models.filter(a=>a.label.toLowerCase().includes(query.toLowerCase())).map(a=>
          <button className="vs-item" key={a.id} aria-pressed={a.id===key} onClick={()=>choose(a)}>
            <b>{a.label}</b><small>{label(a)} · {units(a.size)} · {a.modes==='ti'?'文生 / 图生':a.modes==='t'?'文生':'图生'}</small>
          </button>)}</section>
      <section><div className="vs-row"><h3>{m.label}</h3><button onClick={()=>refresh(v=>v+1)}>重新扫描</button></div>
        <small>建议显存约 {m.vram} GB · 取决于分辨率和卸载配置</small>
        <p>本地目录</p><code>{m.directory}</code>
        <p>磁盘可用 {units(m.free)} · 还需 {units(m.remaining)}</p>
        <TransferBar model={m}/>
        {m.issue&&<p className="vs-warn">{m.issue}</p>}
        {m.free<m.remaining&&<p role="alert">磁盘空间不足，请先释放空间</p>}
        {m.gated&&!m.ready&&<p>此模型需要授权。请取得访问权限后按文件清单放入本地目录，并重新扫描。 <button onClick={()=>void act(()=>openUrl('https://huggingface.co/Lightricks/LTX-2.5'))}>打开授权页面</button></p>}
        <div className="vs-line">
          {!m.gated&&<select aria-label="下载源" value={source} disabled={busy(m)} onChange={e=>setSource(e.target.value)}>
            <option value="global">Hugging Face 优先</option><option value="cn">国内镜像优先</option></select>}
          {busy(m)?<button onClick={()=>manage('pause')}>{m.task?.phase==='queued'?'移出队列':'暂停'}</button>:<>
            {!m.ready&&!m.gated&&<button className="primary" disabled={sending||m.free<m.remaining} onClick={()=>manage('download')}>
              {transfer?'加入下载队列':m.task?.phase==='error'?'重试下载':m.files.some(f=>f.status==='invalid')?'修复文件':m.files.some(f=>f.partial)?'继续下载':'下载模型'}</button>}
            <button disabled={sending} onClick={()=>manage('verify')}>校验文件</button>
            {m.ready&&<button className="primary" disabled={!!m.issue} onClick={()=>setLibrary(false)}>使用此模型</button>}
          </>}
        </div>
        <p>文件清单 · {m.files.filter(f=>['verified','present'].includes(f.status)).length} / {m.files.length}</p>
        <small>扫描按文件大小判断，校验会读取完整文件。下载自动续传并验证摘要，修复只替换校验失败的模型文件。</small>
        {m.files.map(f=><details key={f.path}><summary>{f.name.split('/').pop()} · {units(f.size)} · {f.partial&&f.status==='missing'?'已下载 '+units(f.partial):phases[f.status]}</summary>
          <small>{f.repository} / {f.name}</small><code>{f.path}</code></details>)}
      </section>
    </div>:<div className="vs-grid">
      <section>
        <label>生成模型<select value={key} onChange={e=>choose(models.find(a=>a.id===e.target.value)!)}>
          {models.map(a=><option key={a.id} value={a.id}>{a.label} · {label(a)}</option>)}</select></label>
        <div className="vs-row"><small>约 {m.vram} GB 显存 · {m.fps} FPS</small><button onClick={()=>setLibrary(true)}>管理文件</button></div>
        {(!m.ready||m.issue||busy(m))&&<><TransferBar model={m}/><button onClick={()=>setLibrary(true)}>{m.issue||'查看下载与校验'}</button></>}
        <div className="vs-line">{['t','i'].map(t=><button key={t} aria-pressed={mode===t} disabled={!m.modes.includes(t)} onClick={()=>setMode(t)}>{t==='t'?'文生视频':'图生视频'}</button>)}</div>
        {mode==='i'&&<div className="vs-line"><Frame name="首帧" value={first} change={setFirst} fail={fail}/>{tail&&<Frame name="尾帧（可选）" value={last} change={setLast} fail={fail}/>}</div>}
        <label>提示词<textarea rows={4} value={prompt} placeholder="描述主体动作、镜头和环境…" onChange={e=>setPrompt(e.target.value)}/></label>
        {!h3&&!key.startsWith('hy')&&<label>负面提示词<input value={negative} placeholder="可选" onChange={e=>setNegative(e.target.value)}/></label>}
        <div className="vs-line"><button onClick={()=>preset(key,true)}>快速预览</button><button onClick={()=>preset(key,false)}>标准质量</button></div>
        <div className="vs-pair">
          <label>分辨率<select value={size} onChange={e=>setSize(e.target.value)}>{sizes.map(s=><option key={s}>{s}</option>)}</select></label>
          <label>时长 · 帧数<select value={frames} onChange={e=>setFrames(+e.target.value)}>{Array.from({length:20},(_,i)=>h3?22+i*17:1+(i+1)*stride).filter(n=>n<=(h3?175:cog?49:81)).map(n=><option key={n} value={n}>{(n/m.fps).toFixed(2)} 秒 · {n} 帧</option>)}</select></label>
          <label>推理步数<input type="number" min={1} max={60} disabled={key==='ltxt'} value={steps} onChange={e=>setSteps(+e.target.value)}/></label>
          <label>种子<input type="number" min={0} max={2147483647} value={seed} onChange={e=>setSeed(+e.target.value)}/></label>
        </div>
        {!['wan21','cog2'].includes(key)&&<div className="vs-line">
          {!ltx&&<select aria-label="量化" disabled={h3} value={quantization} onChange={e=>setQuant(e.target.value)}>
            {h3?<option value="nf4">NF4</option>:<><option value="none">原始精度</option><option value="int8">INT8</option>{key!=='cog5'&&<option value="fp8">FP8</option>}</>}</select>}
          <label><input type="checkbox" disabled={h3} checked={offload} onChange={e=>setOffload(e.target.checked)}/>{ltx?'磁盘':'CPU'} 卸载</label>
          {['wan22','a14i','a14t','wan14i','wan14t'].includes(key)&&<label><input type="checkbox" checked={tiled} onChange={e=>setTiled(e.target.checked)}/>分块</label>}
        </div>}
        {key==='cog5'&&offload&&<small>本机测试中 CPU 卸载可能导致画面近乎纯色，建议优先关闭。</small>}
        <button className="primary vs-start" disabled={sending||!!offline||!!active||!m.ready||!!m.issue||busy(m)||!prompt.trim()||(mode==='i'&&!first)||steps<1||steps>60} onClick={generate}>生成视频</button>
      </section>
      <section>
        {active&&<><div className="vs-row"><b>{phases[active.phase]} {active.step||0}/{active.steps} {active.eta?' · 约 '+time(active.eta):''}</b>
          <button onClick={()=>void act(async()=>{await api(base+'jobs/'+active.id+'/cancel',{})})}>取消任务</button></div>
          <progress max={active.steps} value={active.step}/></>}
        <div className="vs-screen">{current?.phase==='done'?<video key={current.id} controls playsInline ref={player} onLoadedData={()=>canCapture(current.id)} onError={()=>fail('本机无法解码该视频，请尝试保存 MP4 后播放')} crossOrigin="anonymous" src={url(current.id)}/>:
          <span>{current?phases[current.phase]:'视频预览'}<small>{current?.error||(!current?'生成完成后可在这里播放、保存或截取首帧':'')}</small></span>}</div>
        {current?.phase==='done'&&<div className="vs-line"><button onClick={()=>void act(()=>download(current))}>保存 MP4</button><button disabled={playable!==current.id} onClick={capture}>当前帧作为首帧</button>
          <small>{current.width} × {current.height} · {current.frames} 帧</small></div>}
        {current?.warning&&<p className="vs-warn">{current.warning}</p>}
        <h3>生成历史</h3>
        {!history.length&&<small>暂无记录</small>}
        {history.map(j=><button key={j.id} className="vs-item" aria-pressed={j.id===current?.id} onClick={()=>select(j.id)}>
          <b>{j.prompt}</b><small>{models.find(a=>a.id===j.model)?.label} · {phases[j.phase]} · {new Date(j.created*1000).toLocaleString()}</small>
        </button>)}
      </section>
    </div>}
  </div>
}
