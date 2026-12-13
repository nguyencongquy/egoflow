const { chromium } = require(process.env.PW || "playwright");
const { pathToFileURL } = require("node:url");
const assert = require("node:assert/strict");
(async () => {
  const b = await chromium.launch({channel:"chrome"});
  try {
    const p = await b.newPage({viewport:{width:1150,height:950},offline:true});
    const errors = [];
    p.on("pageerror", e => errors.push(e.message));
    await p.goto(pathToFileURL(process.argv[2]).href);
    const ids = await p.locator('#case option').evaluateAll(x => x.map(o => o.value));
    assert.equal(ids.length, 6);
    for (const id of ids) {
      await p.selectOption('#case',id);
      assert.equal(await p.locator('#score').isVisible(), false);
      await p.selectOption('#method','multi');
      await p.locator('#reveal').click();
      assert.match(await p.locator('#score').textContent(), /IoU/);
      await p.locator('#frame').press('End');
      assert.match(await p.locator('#frameN').textContent(), /^F\d+$/);
    }
    assert.deepEqual(errors,[]);
    if (process.argv[3]) await p.screenshot({path:process.argv[3], fullPage:true});
    await p.setViewportSize({width:390,height:850});
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
    console.log("PASS: offline Chrome, six cases, method selection, hidden/revealed references, frame slider, responsive width");
  } finally {
    await b.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
