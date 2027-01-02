import {render, fireEvent, screen, waitFor} from '@testing-library/react'
import {afterEach, expect, it, vi} from 'vitest'
import {VideoStudio} from '../src/VideoStudio'
vi.mock('../src/services/apiBase',()=>({getApiBaseUrl:()=>''}))
const files=[{name:'weights.bin',size:1000000000,status:'missing',partial:200000000,path:'/video/weights.bin',repository:'Wan-AI/test'}]
const entry={id:'wan22',label:'Wan 2.2',directory:'/video',modes:'ti',fps:16,vram:24,ready:false,
  remaining:800000000,free:2e9,size:1e9,files,issue:''}
function fixture(){
 const fetcher=vi.fn(async (url:string, options?:RequestInit)=>({ok:true,json:async()=>options?.method==='POST'?'job':
  url.endsWith('/jobs')?[]:[entry,{...entry,id:'h3',label:'MiniMax',ready:true,remaining:0,files:[{...files[0],status:'present',partial:0}]}]}))
 vi.stubGlobal('fetch',fetcher)
 return fetcher
}
afterEach(()=>vi.unstubAllGlobals())
it('shows missing bytes and submits a resume using the selected source',async()=>{
 const requests=fixture()
 render(<VideoStudio manageModels/>)
 expect(await screen.findByText('/video')).toBeInTheDocument()
 expect(screen.getByText(/还需 800.0 MB/)).toBeInTheDocument()
 fireEvent.change(screen.getByLabelText('下载源'),{target:{value:'cn'}})
 fireEvent.click(screen.getByText('继续下载'))
 await waitFor(()=>expect(requests).toHaveBeenCalledWith('/api/studio/video/models/wan22/download?source=cn',expect.objectContaining({method:'POST'})))
})
it('gates generation on files and selects aligned H3 parameters without stale Wan options',async()=>{
 const requests=fixture()
 render(<VideoStudio/>)
 fireEvent.change(await screen.findByLabelText('提示词'),{target:{value:'a fox'}})
 expect(screen.getByText('生成视频')).toBeDisabled()
 fireEvent.change(screen.getByLabelText('生成模型'),{target:{value:'h3'}})
 expect(screen.queryByText('分块')).toBeNull()
 fireEvent.click(screen.getByText('图生视频'))
 expect(screen.getByLabelText('尾帧（可选）')).toBeInTheDocument()
 expect(screen.getByText('生成视频')).toBeDisabled()
 fireEvent.click(screen.getByText('文生视频'))
 fireEvent.click(screen.getByText('快速预览'))
 fireEvent.click(screen.getByText('生成视频'))
 await waitFor(()=>expect(requests.mock.calls.some(([url,opts])=>url.endsWith('/jobs')&&opts?.method==='POST')).toBe(true))
 const post=requests.mock.calls.find(([url,opts])=>url.endsWith('/jobs')&&opts?.method==='POST')
 expect(JSON.parse(String(post?.[1]?.body))).toMatchObject({model:'h3',frames:22,quantization:'nf4',first:'',last:'',steps:4})
})
