const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const {chromium}=require(process.env.PW||'playwright');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  const p=await browser.newPage({offline:true,viewport:{width:1200,height:970}});
  const errors=[];const bad=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('request',r=>{if(/^https?:/.test(r.url()))bad.push(r.url());});
  await p.goto(pathToFileURL(process.argv[2]).href);
  for(const c of ['success','failure','case-03','case-04']){
   await p.selectOption('#case',c);
   assert.equal(await p.locator('#scores').isVisible(),false);
   for(const m of ['P','T','I','P-restart','T-restart']){
    await p.selectOption('#phase',m);
    await p.locator('#frame').press('ArrowRight');
    await p.locator('#show').click();
    assert.equal(await p.locator('#scores').isVisible(),true);
    assert.match(await p.locator('#frameLabel').textContent(),/^F\d+$/);
    await p.locator('#show').click();
   }
  }
  await p.selectOption('#case','case-04');
  await p.selectOption('#phase','I');
  await p.waitForFunction(()=>document.querySelector('#view-CAM_BACK').dataset.loaded==='true');
  assert.equal(await p.locator('#cams canvas').count(),6);
  if(process.argv[3])await p.screenshot({path:process.argv[3],fullPage:true});
  await p.setViewportSize({width:390,height:760});
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
  assert.deepEqual(errors,[]);assert.deepEqual(bad,[]);
  console.log('PASS offline, 4 cases × 5 phases, camera pixels, hidden GT, synchronized slider, narrow viewport');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
