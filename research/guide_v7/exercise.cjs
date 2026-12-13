const {chromium}=require('playwright'),fs=require('fs');
(async()=>{let base=fs.readFileSync(process.argv[2],'utf8').split(' ')[0];
if(!/^http:\/\/127\.0\.0\.1:\d+\/studio.html#\/$/.test(base)||base.includes('58942'))throw Error(base);
const b=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']})
try{
const p=await b.newPage({viewport:{width:1550,height:980}});
p.setDefaultTimeout(9000);
p.on('pageerror',e=>console.error('err',e.message));p.on('response',async r=>{if(r.status()>=400)console.log('response',r.status(),r.url(),(await r.text()).slice(0,200))});
p.on('dialog',async d=>{console.log('dialog',d.message());await d.accept()})
await p.goto(base+'scenes/v7-01');
await p.waitForSelector('#pilot-next');
await p.getByRole('button',{name:'17',exact:true}).first().click();
await p.waitForTimeout(800);
await p.click('#pilot-predict');
await p.waitForFunction(()=>document.querySelector('#next-action').innerText.includes('ΔXY'),null,{timeout:5000});
console.log(await p.innerText('#next-action'));
await p.click('#pilot-track');await p.click('#pilot-jump',{timeout:4000});await p.waitForTimeout(800);
console.log(await p.innerText('#next-action'));
}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1})
