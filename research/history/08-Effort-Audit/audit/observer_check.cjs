const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const {pathToFileURL}=require('node:url');
const {resolve}=require('node:path');
const fs=require('node:fs');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
   const p=await browser.newPage({acceptDownloads:true});
   const errors=[];
   p.on('pageerror',e=>errors.push(String(e)));
   p.on('request',r=>{if(!r.url().startsWith('file:')&&!r.url().startsWith('blob:'))errors.push(r.url());});
   await p.goto(pathToFileURL(resolve('pilot/observer.html')).href);
   for(const [name,value] of Object.entries({session_id:'script-smoke',operator_code:'TEST',tool_build:'fixture',task_id:'T00',package_sha256:'assets',seed_sha256:'blank'})){
     await p.locator('[name="'+name+'"]').fill(value);
   }
   await p.getByRole('button',{name:'Bắt đầu phiên'}).click();
   const action=async value=>{
     await p.locator('#action').selectOption(value);
     await p.getByRole('button',{name:'Ghi biến cố'}).click();
   };
   await action('accepted');
   assert.match(await p.locator('#status').innerText(),/Ghi export/);
   await action('draw');await action('export');await action('accepted');
   const [download]=await Promise.all([p.waitForEvent('download'),p.locator('#download').click()]);
   const text=fs.readFileSync(await download.path(),'utf8');
   const events=text.trim().split('\n').map(JSON.parse);
   assert.deepEqual(events.map(x=>x.action),['start','draw','export','accepted']);
   assert(events.every(x=>x.source_kind==='scripted'));
   assert.deepEqual(errors,[]);
   fs.writeFileSync('test/mock/observer-smoke.jsonl',text);
   console.log('PASS: browser-only observer, acceptance guard, JSONL download and no external calls');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
