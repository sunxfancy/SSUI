const {chromium}=require('@playwright/test');
const path=require('node:path');
const assert=require('node:assert/strict');
(async()=>{
 const [port,stage]=process.argv.slice(2);
 const b=await chromium.connectOverCDP('http://127.0.0.1:'+port);
 const p=b.contexts()[0].pages()[0];
 p.setDefaultTimeout(12000);
 try {
 console.log((await p.locator('body').innerText()).slice(0,240));
 if(stage==='inspect')return;
 await p.route(/\/api\/(studio\/|available_models|adapter-info)/,async r=>{
 const u=new URL(r.request().url()); u.hostname='127.0.0.1';u.port='17429';
 const res=await r.fetch({url:u.href,timeout:30000});
 await r.fulfill({response:res,headers:{...res.headers(),'access-control-allow-origin':new URL(p.url()).origin}});
 });
 const btn=name=>p.getByRole('button',{name,exact:true}).first();
 await btn('LoRA 训练中心').click();
 const panel=p.locator('.studio:visible').last();
 const config=path.resolve('build/dual-fixture/demo.loratrain');
 await panel.getByLabel('配置文件',{exact:true}).fill(config);
 await btn('载入已有配置').click();
 await p.getByLabel('低噪声秩',{exact:true}).last().waitFor();
 assert.equal(await p.getByLabel('低噪声秩',{exact:true}).last().inputValue(),'3');
 if(stage==='pause'){
 await panel.getByRole('button',{name:'开始训练'}).click();
 await btn('继续').waitFor({timeout:90000});
 await p.screenshot({path:'build/dual-pause.png'});
 await btn('保存并中断').click();
 await p.getByText(/已中断/).first().waitFor({timeout:30000});
 }else{
 await btn('从第 3 步续训').click();
 await p.locator('.studio:visible img[alt="结果"]').first().waitFor({timeout:90000});
 await panel.getByRole('button',{name:'模型库',exact:true}).click();
 await panel.getByText('双专家 · 复制路径',{exact:true}).waitFor();
 assert.equal(await panel.getByText('dualDemo',{exact:true}).count(),1);
 await p.screenshot({path:'build/dual-'+stage+'.png'});
 }
 console.log('PASS',stage);
 }finally{console.log((await p.locator('body').innerText()).slice(-480));await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
