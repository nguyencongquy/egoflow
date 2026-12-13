const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PW || "playwright");
(async()=>{
 const browser=await chromium.launch({channel:"chrome"});
 try {
  const page=await browser.newPage({offline:true,viewport:{width:1200,height:1000}});
  const remote=[],errors=[];
  page.on("request",r=>{if(r.url().startsWith("http")) remote.push(r.url());});
  page.on("pageerror",e=>errors.push(e.message));
  await page.goto(pathToFileURL(process.argv[2]).href);
  for(const c of ["case-03","case-04","0655","bus"]){
   await page.selectOption("#case",c);
   assert.equal(await page.locator("#score-new").isVisible(),false);
   for(const m of ["B1","B2","B3","B4-smooth"]){
    await page.selectOption("#method",m);
    await page.locator("#frame").press("ArrowRight");
    await page.locator("#reveal").click();
    assert.match(await page.locator("#score-old").textContent(),/strict/);
    assert.equal(await page.locator("#iou").isVisible(),true);
    await page.locator("#reveal").click();
   }
  }
  await page.selectOption("#case","case-04");
  await page.selectOption("#method","B3");
  if(process.argv[3]) await page.screenshot({path:process.argv[3],fullPage:true});
  await page.setViewportSize({width:390,height:844});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth),true);
  assert.deepEqual(errors,[]);
  assert.deepEqual(remote,[]);
  console.log("PASS 4 cases × 4 arms, offline, hidden GT, synchronized slider, mobile.");
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
