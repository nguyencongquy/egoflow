const {chromium}=require("playwright"),fs=require("fs"),cp=require("child_process")
const srv=cp.spawn('./launch.command',[],{detached:true})
srv.stderr.on('data',d=>console.log(String(d).slice(0,100)))
async function run(){
let browser
try{
let url=await new Promise((res,rej)=>{srv.stdout.once('data',d=>res(String(d).trim()));srv.once('exit',()=>rej(Error('server closed')))})
if(!url.startsWith('http://127.0.0.1:')||new URL(url).port=='58942')throw Error(url)
browser=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']})
let p=await browser.newPage({viewport:{width:1320,height:860}})
p.on('pageerror',e=>console.log('err',String(e)))
await p.route('**/*',r=>r.request().url().startsWith(new URL(url).origin+'/')||r.request().url().startsWith('file://')?r.continue():r.abort())
await p.goto('file://'+process.cwd()+'/DEMO_OFFLINE_VI.html')
for(let id of ['01','02','03','04','05','06','07','08']){
await p.selectOption('#caseId',id)
await p.check('#gt')
await p.locator('#steps button').nth(1).click()
console.log(id,await p.locator('#meta').innerText())
}
await p.selectOption('#caseId','02');await p.locator('#steps button').nth(1).click()
await p.waitForTimeout(350);await p.screenshot({path:'cache/preview.png'})
await p.goto(url)
await p.waitForTimeout(1700)
console.log('Studio', (await p.locator('body').innerText()).slice(0,260))
await p.goto('file://'+process.cwd()+'/observer.html')
console.log('observer',await p.title())
}finally{if(browser)await browser.close();process.kill(-srv.pid,'SIGTERM')}
}
run()
