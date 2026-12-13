const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PW || "playwright");
(async()=>{
  const b=await chromium.launch({channel:"chrome",args:["--enable-unsafe-swiftshader"]});
  const p=await b.newPage({viewport:{width:1440,height:950}});
  const errors=[];
  p.on("pageerror",e=>errors.push(e.message));
  try{
    await p.goto(pathToFileURL(process.argv[2]).href);
    assert.equal(await p.locator("#object").inputValue(),"0655");
    assert.match(await p.locator("#result").innerText(),/kiểm F20 trước/);
    assert.equal(await p.locator(".tile.fail").count(),0);
    await p.locator("#reveal").click();
    await p.locator("#round").selectOption("1");
    assert.match(await p.locator("#result").innerText(),/38 đạt, 0 cần sửa/);
    await p.screenshot({path:process.argv[3],fullPage:true});
    await p.locator("#object").selectOption("bus");
    assert.match(await p.locator("#result").innerText(),/kiểm F5 trước/);
    await p.locator("#reveal").click();
    assert.equal(await p.locator(".tile.fail").count(),0);
    await p.locator("#object").selectOption("case-03");
    assert.match(await p.locator("#result").innerText(),/kiểm F15 trước/);
    assert.deepEqual(errors,[]);
    console.log("PASS demo static. 0655 F20, result toggle, bus F5, case 03 F15.");
  }finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
