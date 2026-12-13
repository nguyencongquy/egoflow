const {chromium}=require('playwright')
async function test(){
const b=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']})
try{
let p=await b.newPage({viewport:{width:1280,height:860}});p.setDefaultTimeout(4800)
p.on('pageerror',e=>console.log('err',String(e)))
await p.goto('file://'+process.cwd()+'/QC.html')
await p.check('#zoom')
for(let k of Object.keys(await p.evaluate(()=>Object.fromEntries(Object.entries(D).map(([id,r])=>[id,r.length])))).sort()){
 await p.selectOption('#sel',k)
 const n=await p.locator('#steps button').count()
 for(let j=0;j<n;j++){
 await p.locator('#steps button').nth(j).click()
 await p.waitForFunction(()=>R.canvas.dataset.ready=='1')
 }
 console.log('RGB',k,n)}
await p.selectOption('#sel','03');await p.locator('#steps button').nth(7).click()
await p.waitForTimeout(200);await p.screenshot({path:'preview.png'})
let base=process.argv[2];if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(base)||base.endsWith('58942'))throw Error()
for(let [id,fr] of [['01',12],['02',21],['03',17],['04',23],['05',4],['06',21],['07',17],['08',15]]){
let a=await b.newPage();await a.goto(base+'/studio.html#/scenes/qc-'+id)
await a.getByRole('button',{name:''+fr,exact:true}).click({timeout:6000});await a.waitForTimeout(350)
console.log(id,(await a.locator('body').innerText()).split('\n').filter(l=>/điểm trong|mốc$|Ngoài cảnh|Outside/.test(l)).join(' '));await a.close()
}
}finally{await b.close()}}
test()
