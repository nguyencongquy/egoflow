const assert = require("node:assert/strict");
const {writeFileSync} = require("node:fs");
const {chromium} = require(process.env.PW || "playwright");
const root = process.env.RUN_OUT;
const origin = process.env.STUDIO || "http://127.0.0.1:58953";
const token = "clean-scene-0916";
const path = origin+"/api/scenes/"+token;
const url = origin+"/studio.html#/scenes/"+token;
const ids = ["demo-A","demo-B","demo-C"];
async function api(sub="", body, method) {
  const r=await fetch(path+sub,{method:method || (body?"POST":"GET"),headers:{"Content-Type":"application/json"},
    body:body?JSON.stringify(body):undefined});
  assert.equal(r.status,200,await r.clone().text());
  return r.json();
}
async function addBox(id,i,shift=0) {
  const revision=(await api()).scene.revision;
  const body={base_revision:revision,frame_index:i,track_id:id,nuscenes_category:"vehicle.car",
    frame:"global",center_xyz:[703.1+i*.28,1825.3+shift,1.52],size_wlh:[1.8,4.4,1.7],yaw_deg:-40+i*.6,
    auto_extrapolate:true};
  await api("/boxes",body);
}
(async()=>{
  const browser=await chromium.launch({channel:"chrome",args:["--enable-unsafe-swiftshader"]});
  const page=await browser.newPage({viewport:{width:1500,height:950}});
  page.setDefaultTimeout(13000);
  const log={console:[], network:[]};
  page.on("pageerror", e=>log.console.push(e.message));
  page.on("response", e=>{if (e.url().includes("/camera/")) log.network.push([e.status(),e.url()]);});
  page.on("dialog", d=>d.accept());
  const wait=async i=>page.waitForFunction(n=>document.querySelector("#timeline-frame-label").textContent.startsWith("F"+n+" /") &&
    document.querySelector("#frame-message").hidden,i);
  const jump=async i=>{await page.locator(".frame-cell").nth(i).click();await wait(i);};
  const choose=async id=>page.locator(".track-item[title='"+id+"']").click();
  const snap=async name=>page.screenshot({path:root+"/"+name+".png"});
  const selectRender=async()=>page.locator('#three-mount [data-source="preview"]').evaluateAll(nodes=>nodes.map(n=>[n.textContent,n.dataset.selected]));
  try {
    for(const [i,id] of ids.entries()) await addBox(id,0,i*3.1);
    await page.goto(url);
    await wait(0);
    await page.locator('[data-lidar-mode="annotation"]').click();
    await choose(ids[0]);
    let rev=(await api()).scene.revision;
    await jump(4);
    await page.locator('#three-mount [data-source="preview"]').waitFor({state:"attached"});
    log.TR11={rendered:await selectRender(),previews:(await api("/frames/4?include_points=false")).previews.map(b=>b.track_id),
              revision:rev,after:(await api()).scene.revision};
    assert.equal(log.TR11.rendered.length,1);
    assert.equal(log.TR11.previews.length,3);
    assert.equal(log.TR11.revision,log.TR11.after);
    await page.locator("#camera-choice").selectOption({label:"6 camera"});
    await page.waitForFunction(()=>[...document.querySelectorAll("#rgb-grid [data-camera]")].filter(t=>t.cameraImage?.naturalWidth).length===6);
    log.CAM01=await page.locator("#rgb-grid [data-camera]").evaluateAll(nodes=>nodes.map(t=>[t.dataset.camera,t.textContent,t.cameraImage.naturalWidth]));
    await snap("TR11-selected-only");
    await page.keyboard.press("Escape");
    assert.equal((await api()).scene.revision,rev);
    assert.equal((await selectRender()).length,0);
    await addBox(ids[0],4);
    await page.reload();
    await wait(0);
    await choose(ids[0]);
    await jump(12);
    log.TR12={selected:await page.locator(".track-item.is-selected").getAttribute("title"),rendered:await selectRender(),
      stored:(await api("/frames/12?include_points=false")).boxes.length};
    assert.equal(log.TR12.selected,ids[0]);
    assert.equal(log.TR12.rendered.length,0);
    assert.equal(log.TR12.stored,0);
    await snap("TR12-after-bounded-tail");
    await page.locator("#camera-choice").selectOption({label:"6 camera"});
    await page.waitForFunction(()=>[...document.querySelectorAll("#rgb-grid [data-camera]")].every(t=>t.cameraImage?.naturalWidth));
    const issue=(await api("/issues",{frame_index:2,track_id:ids[0],comment:"QC browser fixture",severity:"blocker"})).issue;
    await page.reload();
    await wait(0);
    await page.locator('[data-rail="qa"]').click();
    await page.getByText("QC browser fixture",{exact:true}).click();
    await wait(2);
    assert.equal(await page.locator(".track-item.is-selected").getAttribute("title"),ids[0]);
    await page.locator("#camera-choice").selectOption({label:"6 camera"});
    await page.waitForFunction(()=>[...document.querySelectorAll("#rgb-grid [data-camera]")].filter(t=>t.cameraImage?.naturalWidth).length===6);
    log.CAM05={frame:(await api("/frames/2?include_points=false")).frame.frame_index,
      selected:await page.locator(".track-item.is-selected").getAttribute("title"),
      labels:await page.locator("#rgb-grid [data-camera]").allTextContents()};
    const inspect=page.getByText("Vị trí, kích thước và góc xoay",{exact:true});
    await inspect.click();
    let state=await api();
    const visibleBefore=await page.locator("#rgb-grid canvas").evaluateAll(c=>c.map(x=>x.toDataURL()));
    const x=page.locator("#insp-x");
    await x.fill(String(Number(await x.inputValue())+.35));
    const y=page.locator("#insp-yaw");
    await y.fill(String(Number(await y.inputValue())+14));
    const w=page.locator("#insp-w");
    await w.fill(String(Number(await w.inputValue())+.2));
    await w.blur();
    await page.waitForFunction(before=>[...document.querySelectorAll("#rgb-grid canvas")].some((c,i)=>c.toDataURL()!==before[i]),visibleBefore);
    await page.locator("#rgb-grid [data-camera]").first().click();
    await page.locator("#rgb-grid canvas").waitFor({state:"visible"});
    await page.locator("#rgb-grid canvas").hover();
    await page.mouse.wheel(0,-240);
    assert.equal((await api()).scene.revision,state.scene.revision);
    log.CAM03={readonly:true,resized:true,changeDetected:true};
    await page.keyboard.press("Escape");
    await page.locator("#zoom-out").click();
    await page.route("**/frames/3?stride=1",async route=>{
      await route.fulfill({json:await api("/frames/3")}).catch(()=>{});
    });
    await page.unroute("**/frames/3?stride=1");
    await page.route("**/frames/3?stride=1",async route=>{
      const response=await route.fetch();
      const value=await response.json();
      delete value.frame.camera_models.CAM_FRONT.calibration;
      await route.fulfill({response,json:value});
    });
    await jump(3);
    await page.locator("#camera-choice").selectOption({label:"6 camera"});
    const invalid=page.locator('[data-camera="CAM_FRONT"]');
    await invalid.getByText(/Thiếu hiệu chuẩn/).waitFor();
    await page.waitForFunction(()=>document.querySelector('[data-camera="CAM_FRONT"]').cameraImage?.naturalWidth>0);
    assert.deepEqual(await invalid.locator("canvas").evaluate(c=>c.hits),[]);
    log.CAM04={missingCalibration:true,hits:0};
    await snap("CAM04-missing-calibration");
    assert.deepEqual(log.console,[]);
    console.log("PASS browser baseline audit. Observed existing TR-11/TR-12 discrepancies.");
  } finally {
    writeFileSync(root+"/browser-audit.json",JSON.stringify(log,null,2));
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
