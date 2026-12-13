const {chromium}=require('playwright');
const {readFileSync,writeFileSync}=require('node:fs');
const {resolve}=require('node:path');
const {performance}=require('node:perf_hooks');
const t=JSON.parse(readFileSync('scratch/browser-target.json'));
if(!Number.isInteger(t.port)||t.port===58942)throw Error('Unexpected port');
const base='http://127.0.0.1:'+t.port, route=base+'/api/scenes/'+t.token;
const rows=[], results={}, errors=[];
const mark=async(action,fn)=>{
  const start=performance.now();
  try{const value=await fn();rows.push({action,start_ms:start,end_ms:performance.now(),outcome:'ok'});return value;}
  catch(e){rows.push({action,start_ms:start,end_ms:performance.now(),outcome:'error'});throw e;}
};
const read=async(s,options)=>{
  const res=await fetch(route+s,options);
  return {http:res.status,...await res.json()};
};
const frame=(i)=>read('/frames/'+i+'?include_points=false');
const post=(s,d)=>read(s,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});
(async()=>{
const browser=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']});
const page=await browser.newPage({viewport:{width:1440,height:900}});
await page.route('**/*',r=>r.request().url().startsWith(base+'/')?r.continue():r.abort());
page.on('dialog',d=>d.accept());
page.on('pageerror',e=>errors.push(String(e)));
page.setDefaultTimeout(8500);
const ready=async(n)=>page.waitForFunction(i=>document.querySelector('#frame-message').hidden&&document.querySelector('#timeline-frame-label').textContent.startsWith('F'+i+' /'),n);
const jump=async(n)=>mark('jump',async()=>{await page.locator('.frame-cell').nth(n).click();await ready(n);});
const commit=async(n)=>mark('confirm',async()=>{
  const rev=(await frame(n)).scene.revision;
  await page.keyboard.press('k');
  await page.waitForFunction(()=>!document.querySelector('#frame-message').hidden||document.querySelector('#workspace-save-state').textContent!=='Đang lưu…');
  for(let i=0;i<60;i++){if((await frame(n)).scene.revision>rev)return;await new Promise(r=>setTimeout(r,100));}
  throw Error('No confirmation at F'+n);
});
const cameraState=()=>page.locator('#rgb-grid [data-camera]').evaluateAll(nodes=>nodes.map(t=>({channel:t.dataset.camera,
  caption:t.textContent,loaded:Boolean(t.cameraImage?.complete&&t.cameraImage.naturalWidth),hits:t.querySelector('canvas').hits?.map(x=>x.id)||[]})));
const showSix=async()=>{await page.locator('#camera-choice').selectOption('');await page.waitForFunction(()=>[...document.querySelectorAll('#rgb-grid [data-camera]')].filter(t=>t.cameraImage?.complete&&t.cameraImage?.naturalWidth).length===6);};
const draw=async(offset)=>mark('draw',async()=>{
  await page.locator('#three-mount').focus();await page.keyboard.press('n');
  const m=await page.locator('#three-mount').boundingBox();
  const x=m.x+m.width/2-m.height*.35+offset,y=m.y+m.height*.45;
  await page.mouse.move(x,y);await page.mouse.down();
  await page.mouse.move(x+m.height*.12,y+m.height*.06,{steps:12});await page.mouse.up();
  await page.waitForFunction(()=>document.querySelector('#workspace-save-state').textContent.includes('Chỉnh thử'));
});
try {
  await page.goto(base+'/studio.html#/scenes/'+t.token);await ready(0);
  results.blank={boxes:(await frame(0)).boxes.length};
  await mark('claim',async()=>{await page.getByRole('button',{name:'Nhận cảnh',exact:true}).click();await page.getByRole('button',{name:'Trả cảnh',exact:true}).waitFor();});
  await page.locator('#draw-class').selectOption('vehicle.car');
  await page.locator('.lidar-view-options summary').click();
  await page.locator('#lidar-preset').selectOption({label:'Từ trên'});
  await page.locator('.lidar-view-options summary').click();
  await draw(0);await commit(0);
  const a=(await frame(0)).boxes[0].track_id;
  await jump(4);
  results.one={track:a,preview:(await frame(4)).previews.find(p=>p.track_id===a)?.source,
    labels:await page.locator('#three-mount [data-source="preview"]').count()};
  await commit(4);
  results.confirmed=(await frame(4)).boxes.map(x=>({id:x.track_id,source:x.source}));
  await jump(12);
  results.afterTail={forTrack:(await frame(12)).previews.find(p=>p.track_id===a)||null,
    needsAction:await page.locator('#btn-next-anchor').isVisible()};
  await page.screenshot({path:'results/after-tail.png'});
  await mark('next_anchor_start',()=>page.keyboard.press('k'));
  results.afterTail.extraDraft=await page.locator('#workspace-save-state').textContent();
  await mark('cancel',()=>page.keyboard.press('Escape'));
  await jump(0);
  for(const offset of [140,260]){await draw(offset);await commit(0);}
  await jump(12);
  // Scene now has one two-anchor track. A separate API-seeded three-single-anchor case uses the same real session.
  await jump(0);
  const r0=await frame(0);
  const original=r0.boxes[0];
  await post('/boxes',{base_revision:r0.scene.revision,frame_index:0,track_id:'AUD-UI-EXTRA',class_name:'car',
      frame:'global',center_xyz:original.center_xyz.map((x,i)=>i===0?x+5:x),rotation_wxyz:original.rotation_wxyz,size_wlh:original.size_wlh});
  await page.reload();await ready(0);
  await jump(4);
  const f4=await frame(4);
  results.multi={api:f4.previews.map(x=>x.track_id),lidarLabels:await page.locator('#three-mount [data-source="preview"]').count(),
      allLidarLabels:await page.locator('#three-mount [data-source]').evaluateAll(xs=>xs.map(x=>[x.dataset.source,x.textContent])),
      sectionCanvases:await page.locator('#pane-top canvas,#pane-front canvas,#pane-side canvas').count()};
  await showSix();
  results.camera4=await cameraState();
  await page.screenshot({path:'results/three-track-jump.png'});
  const issued=await post('/issues',{base_revision:(await frame(4)).scene.revision,frame_index:0,track_id:a,issue_type:'other',severity:'minor',comment:'Audit camera target'});
  results.qcCreate=issued.http;
  await page.reload();await ready(0);await jump(4);
  await page.locator('[data-rail="qa"]').click();
  const item=page.locator('#qa-issue-list li').filter({hasText:'Audit camera target'});
  results.qaButtons=await item.locator('button').allTextContents();
  await mark('jump_issue',async()=>{await item.getByText('Audit camera target').click();await ready(0);});
  results.issueJump={selected:await page.locator('#insp-track-id').getAttribute('title'),expected:a};
  await showSix();results.camera0=await cameraState();
  await page.screenshot({path:'results/qc-camera.png'});
  await page.getByText('Vị trí, kích thước và góc xoay',{exact:true}).click();
  const originalCamera=await cameraState();
  const canvasId=originalCamera.find(x=>x.hits.includes(a))?.channel;
  results.overlayCamera=canvasId||null;
  if(canvasId){
    const css='#rgb-grid [data-camera="'+canvasId+'"] canvas';
    const old=await page.locator(css).evaluate(el=>el.toDataURL());
    for(const id of ['#insp-x','#insp-w','#insp-yaw']){
      const field=page.locator(id), val=Number(await field.inputValue());
      await mark('numeric_edit',async()=>{await field.fill(String(val+(id.includes('yaw')?5:.1)));await field.blur();});
    }
    const changed=await page.locator(css).evaluate(el=>el.toDataURL());
    await mark('camera_expand',()=>page.locator(css).click());
    await page.waitForFunction(()=>document.querySelector('#rgb-grid [data-camera]')?.cameraImage?.complete);
    const area=page.locator(css);
    const cssBefore=await area.evaluate(el=>el.style.transform);
    await area.hover();await mark('camera_zoom',()=>page.mouse.wheel(0,-250));
    const cssZoom=await area.evaluate(el=>el.style.transform);
    const box=await area.boundingBox();
    await mark('camera_pan',async()=>{await page.mouse.move(box.x+box.width/2,box.y+box.height/2);await page.mouse.down();await page.mouse.move(box.x+box.width/2+30,box.y+box.height/2+20,{steps:4});await page.mouse.up();});
    const cssPan=await area.evaluate(el=>el.style.transform);
    await page.setViewportSize({width:1250,height:850});
    results.cameraEdits={overlayChanged:old!==changed,zoomChanged:cssBefore!==cssZoom,panChanged:cssZoom!==cssPan,
        canvasAfter:await area.boundingBox(),hits:(await cameraState())[0]?.hits||[]};
    await page.locator('#zoom-out').click();
  }
  await page.keyboard.press('Escape');
  await page.route('**/frames/6/camera/CAM_BACK',r=>r.fulfill({status:404,body:'missing fixture'}));
  await jump(6);
  await page.waitForFunction(()=>document.querySelector('[data-camera="CAM_BACK"]')?.textContent.includes('Lỗi tải ảnh'));
  results.missingCamera=await cameraState();
  await page.screenshot({path:'results/camera-missing.png'});
  const edition=await frame(6);
  results.frame6={boxIds:edition.boxes.map(x=>x.track_id)};
  await page.route('**/frames/8?stride=1',async r=>{
    const response=await r.fetch(), data=await response.json();
    delete data.frame.camera_models.CAM_FRONT.calibration;
    await r.fulfill({response,json:data});
  });
  await jump(8);
  await page.waitForFunction(()=>document.querySelector('[data-camera="CAM_FRONT"]')?.textContent.includes('Thiếu hiệu chuẩn'));
  results.missingCalibration=await cameraState();
  await jump(0);
  await page.locator('#tab-tracks').click();
  await page.locator('.track-item[title="'+a+'"]').click();
  await mark('jump_keyframe',async()=>{await page.keyboard.press('BracketRight');await ready(4);});
  results.keyframeNavigation={selection:await page.locator('#insp-track-id').getAttribute('title'),source:(await frame(4)).boxes.find(x=>x.track_id===a)?.source};
  await jump(6);
  await page.locator('#tab-tracks').click();
  await page.locator('.track-item[title="'+a+'"]').click();
  await commit(6);
  await mark('undo',async()=>{
    const previous=(await frame(6)).scene.revision;
    await page.keyboard.press("Meta+z");
    for(let i=0;i<60;i++){if((await frame(6)).scene.revision>previous)return;await new Promise(r=>setTimeout(r,100));}
    throw Error('Undo did not advance revision');
  });
  results.undoKeyframe=(await frame(6)).boxes.find(x=>x.track_id===a)?.source;
  await mark('export',async()=>{
    await page.getByRole("button",{name:"Xuất nhãn",exact:true}).last().click();
    await page.locator('#export-json-code').waitFor({state:'visible'});
    await page.waitForFunction(()=>document.querySelector('#export-json-code').textContent.trim().startsWith('{'));
  });
  const exp=JSON.parse(await page.locator('#export-json-code').textContent());
  results.export={summaryKeys:Object.keys(exp),mentionsPreview:JSON.stringify(exp).includes('"source":"preview"')};
  await page.keyboard.press('Escape');
  for(const [i,id] of [[4,a],[0,'AUD-UI-EXTRA']]){
    const rev=(await frame(i)).scene.revision;
    await read('/boxes/'+i+'/'+id+'?base_revision='+rev,{method:'DELETE'});
  }
  await page.reload();await ready(0);
  await page.evaluate(async()=>{
    const {Lidar3DViewer}=await import('/js/viewer3d.js');
    const set=Lidar3DViewer.prototype.setBoxes;
    Lidar3DViewer.prototype.setBoxes=function(...args){
      const out=set.apply(this,args);window.__renderedMeshes=[...this.boxes].map(([track,x])=>[track,x.source,x.object.visible]);
      return out;
    };
  });
  await page.locator('#tab-tracks').click();
  await page.locator('.track-item[title="'+a+'"]').click();
  await jump(4);
  results.exactThree={F0:(await frame(0)).boxes.map(x=>x.track_id),api:(await frame(4)).previews.map(x=>x.track_id),
      meshes:await page.evaluate(()=>window.__renderedMeshes),labels:await page.locator('#three-mount [data-source="preview"]').count()};
  const tBefore=(await frame(4)).scene.revision;
  await mark('cancel',()=>page.keyboard.press('Escape'));
  results.exactThree.cancelReadonly=(await frame(4)).scene.revision===tBefore;
} catch(e){results.exception=String(e);results.state=await page.locator('#workspace-save-state').textContent();results.label=await page.locator('#timeline-frame-label').textContent();await page.screenshot({path:'results/browser-last.png'});throw e;}
finally{
  writeFileSync('results/browser-results.json',JSON.stringify({results,rows,errors,is_measured_human_time:false,human_superiority_claim_allowed:false},null,2));
  await browser.close();
}
})().catch(e=>{console.error(e);process.exitCode=1;});
