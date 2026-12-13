const {chromium}=require('playwright'),fs=require('fs');
(async()=>{let base=fs.readFileSync(process.argv[2],'utf8').split(' ')[0];
if(!/^http:\/\/127\.0\.0\.1:\d+\/studio.html#\/$/.test(base)||base.includes('58942'))throw Error(base);
const b=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']})
try{
const p=await b.newPage({viewport:{width:1550,height:980}});
p.setDefaultTimeout(9000);
p.on('pageerror',e=>console.error('err',e.message));p.on('response',async r=>{if(r.status()>=400)console.log('response',r.status(),r.url(),(await r.text()).slice(0,200))});
p.on('dialog',async d=>{console.log('dialog',d.message());await d.accept()})
for(let id of process.argv.slice(3)){
 await p.goto(base+'scenes/v5-'+id);await p.waitForSelector('#pilot-next');await p.click('#pilot-state');await p.waitForFunction(()=>document.getElementById('pilot-state').textContent==='Kết thúc đo');
 await p.click('#btn-fit-points');await p.waitForFunction(()=>document.getElementById('fit-info').textContent!=='');
 console.log(id,await p.innerText('#fit-info'));await p.click('#pilot-next');await p.waitForFunction(()=>!document.getElementById('next-action').textContent.includes('Đang kiểm'));console.log(await p.innerText('#next-action'))
 if(await p.locator('#pilot-jump').count()){
 await p.click('#pilot-jump');await p.waitForTimeout(800);console.log(await p.innerText('#next-action'))
 await p.click('#btn-confirm-keyframe');await p.waitForTimeout(1000);console.log(await p.innerText('#workspace-save-state'),await p.innerText('#next-action'))}
 await p.click('#pilot-state');await p.waitForFunction(()=>document.getElementById('pilot-state').textContent==='Đã ghi phiên')
}
}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1})
