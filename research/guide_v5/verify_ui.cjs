const {chromium}=require('playwright'),fs=require('fs');
(async()=>{const b=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']});try{
const p=await b.newPage({viewport:{width:1512,height:900}});p.setDefaultTimeout(12000)
await p.goto('file://'+process.cwd()+'/QC52.html')
for(let i=1;i<=52;i++){await p.selectOption('select','X'+i);await p.locator('img').evaluate(x=>x.decode());if(await p.locator('tr').count()!=10)throw Error(i)}
console.log('QC 52/52');
let url=fs.readFileSync('server2.log','utf8').split(' ')[0]; if(url.includes('58942'))throw Error()
for(let s of ['control-08','v5-blank-08','v5-08']){
 await p.goto(url+'scenes/'+s);await p.waitForFunction(s=>document.getElementById('studio-scene-name').textContent.includes(s.slice(0,-3)),s)
 await p.waitForTimeout(1000);console.log(s,await p.innerText('#studio-scene-name'),await p.locator('#pilot-next').count())
 if(s=='control-08') {if(await p.locator('#pilot-next').count())throw Error('leak');await p.click('#pilot-state');await p.waitForTimeout(250);await p.click('#pilot-state')}
}
}finally{await b.close()}})()
