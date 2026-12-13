const assert=require("node:assert/strict");
const {writeFileSync}=require("node:fs");
const {chromium}=require(process.env.PW||"playwright");
const root="results";
const t=JSON.parse(require("node:fs").readFileSync("scratch/browser-target.json"));
if(t.port===58942) throw Error("Invalid test port");
const origin="http://127.0.0.1:"+t.port;
(async()=>{
 const b=await chromium.launch({channel:"chrome",args:["--enable-unsafe-swiftshader"]});
 const p=await b.newPage({viewport:{width:1350,height:900}});
 p.setDefaultTimeout(13000);
 const scene=t.token;
 const api=origin+"/api/scenes/"+scene;
 const wait=(i)=>p.waitForFunction(n=>document.querySelector("#timeline-frame-label").textContent.startsWith("F"+n+" /")&&document.querySelector("#frame-message").hidden,i);
 const target=5;
 let injected;
 const out={};
 try {
  await p.goto(origin+"/studio.html#/scenes/"+scene);
  await wait(0);
  const f=await (await fetch(api+"/frames/"+target)).json();
  const sample=await (await fetch(api+"/frames/0?include_points=false")).json();
  const anchor=sample.boxes[0];
  assert(anchor);
  const fixtures=await p.evaluate(async(data)=>{
   const {pose}=await import("/js/camera-projection.js");
   const {Vector3,Quaternion}=await import("/vendor/three/three.module.js");
   const t=k=>pose(k.translation,k.rotation);
   const frame=data.frame, model=frame.camera_models.CAM_FRONT;
   const [lc,le]=frame.lidar_transforms;
   const local=t(le).multiply(t(lc)).invert().multiply(t(model.pose)).multiply(t(model.calibration));
   const q=new Quaternion().setFromRotationMatrix(local);
   return [
     ["behind",new Vector3(0,0,-4)],
     ["out-of-image",new Vector3(22,0,3)],
     ["near-plane",new Vector3(0,0,.30)],
     ["image-edge",new Vector3(3.15,0,5)]
   ].map(([key,v])=>[key,v.applyMatrix4(local).toArray(),[q.w,q.x,q.y,q.z]]);
  },f);
  const cell=i=>p.locator(".frame-cell").nth(i);
  await p.route("**/frames/5?stride=1",route=>route.fulfill({json:injected}));
  for(const [kind,center,rotation] of fixtures){
   injected={...f,previews:[],boxes:[{...anchor,center_lidar_xyz:center,rotation_lidar_wxyz:rotation,
      frame_index:target,size_wlh:kind==="near-plane" ? [.2,.2,1] : [1.3,.9,1.2]}]};
   await cell(0).click(); await wait(0);
   await cell(target).click(); await wait(target);
   await p.locator("#camera-choice").selectOption("CAM_FRONT");
   const tile=p.locator('[data-camera="CAM_FRONT"]');
   await p.waitForFunction(()=>document.querySelector('[data-camera="CAM_FRONT"]')?.cameraImage?.naturalWidth);
   const data=await tile.evaluate(t=>{
     const canvas=t.querySelector("canvas");
     const reference=document.createElement("canvas");
     reference.width=canvas.width;reference.height=canvas.height;
     reference.getContext("2d").drawImage(t.cameraImage,0,0);
     return {hits:canvas.hits.map(x=>x.id),overlay:canvas.toDataURL()!==reference.toDataURL()};
   });
   out[kind]=data;
  }
  assert.equal(out.behind.overlay,false);
  assert.deepEqual(out.behind.hits,[]);
  assert.equal(out["out-of-image"].overlay,false);
  assert.deepEqual(out["out-of-image"].hits,[]);
  assert.equal(out["near-plane"].overlay,true);
  assert.equal(out["image-edge"].overlay,true);
  console.log("PASS CAM-04 behind, out-of-image, near-plane and border in actual renderer.");
 }finally{
  writeFileSync(root+"/camera-edge-browser.json",JSON.stringify(out,null,2));
  await b.close();
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
