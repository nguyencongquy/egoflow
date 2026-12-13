// Local preview using sensor points only. Does not modify size, track ID or persisted labels.
const median = a => a[Math.floor(a.length / 2)];
const sorted = a => a.sort((x,y)=>x-y);
// Centre the inliers before solving the two-slope least-squares system.
function refinePlane(points) {
  const mean=[0,0,0];
  for (const p of points) for (let k=0;k<3;k++) mean[k]+=p[k]/points.length;
  let xx=0,xy=0,yy=0,xz=0,yz=0;
  for (const [u,v,z] of points) {
    const x=u-mean[0], y=v-mean[1], t=z-mean[2];
    xx+=x*x; xy+=x*y; yy+=y*y; xz+=x*t; yz+=y*t;
  }
  const det=xx*yy-xy*xy;
  if (det<.15*xx*yy || det<1) return null;
  const A=(xz*yy-yz*xy)/det,B=(yz*xx-xz*xy)/det;
  const H=median(sorted(points.map(([u,v,z])=>z-A*u-B*v)));
  const residual=median(sorted(points.map(([u,v,z])=>Math.abs(z-H-A*u-B*v))));
  if (Math.hypot(A,B)>.16 || residual>.04) return null;
  return {A,B,H,residual};
}
const reject = reason => ({accepted:false,reason});

export function fitLidarBox(box, samples, neighbors=[], groundOnly=false) {
  const [x,y,z]=box.center_lidar_xyz, [w,l,h]=box.size_wlh;
  const yaw=box.yaw_lidar_deg*Math.PI/180;
  const groundZ=z-h/2, c=Math.cos(yaw), s=Math.sin(yaw);
  const points=[];
  const cells=new Map();
  for (const [px,py,pz] of samples) {
    const dx=px-x,dy=py-y;
    const u=dx*c+dy*s,v=-dx*s+dy*c;
    if (Math.abs(u)>l/2+2 || Math.abs(v)>w/2+2) continue;
    if (Math.abs(pz-z)>h/2+0.9) continue;
    points.push([u,v,pz]);
    if ((Math.abs(u)>l/2+0.3 || Math.abs(v)>w/2+0.3) && Math.abs(pz-groundZ)<0.7) {
      const key=`${Math.floor(u/.65)}:${Math.floor(v/.65)}`;
      const cell=cells.get(key) || [];
      cell.push([u,v,pz]);
      cells.set(key,cell);
    }
  }
  const road=[...cells.values()].filter(cell=>cell.length>=2)
    .map(cell=>cell.sort((a,b)=>a[2]-b[2])[Math.floor((cell.length-1)*0.2)]);
  const quadrant=p=>(p[0]>=0?1:0)+(p[1]>=0?2:0);
  let surface;
  if (road.length>=9 && new Set(road.map(quadrant)).size>=3) {
    let best=[];
    for (let i=0;i<road.length;i+=2) for (let j=i+2;j<road.length;j+=3) {
      const a=road[i], b=road[j], d=road[(j+i+5)%road.length];
      const ux=b[0]-a[0], uy=b[1]-a[1], uz=b[2]-a[2];
      const vx=d[0]-a[0], vy=d[1]-a[1], vz=d[2]-a[2], det=ux*vy-uy*vx;
      if (Math.abs(det)<1) continue;
      const A=(uz*vy-uy*vz)/det,B=(ux*vz-uz*vx)/det;
      if (Math.hypot(A,B)>.16) continue;
      const H=a[2]-A*a[0]-B*a[1];
      const inliers=road.filter(([u,v,t])=>Math.abs(t-(A*u+B*v+H))<0.075);
      if (inliers.length>best.length && new Set(inliers.map(quadrant)).size>=3) {
        best=inliers;

      }
    }
    if (best.length>=Math.max(8,road.length*.72)) surface=refinePlane(best);
  }
  const nearbyGround=(u,v)=>surface ? surface.H+surface.A*u+surface.B*v : groundZ;
  if (groundOnly) {
    if (!surface) return reject("Too few reliable ground points near the box");
    // A tilted sensor changes the projected height of the local vertical axis.
    const [qw,qx,qy,qz]=box.rotation_lidar_wxyz || [1,0,0,0];
    const du=-h*(qx*qz+qw*qy),dv=-h*(qy*qz-qw*qx);
    const bottom=z-h*(.5-qx*qx-qy*qy);
    const delta=nearbyGround(du*c+dv*s,-du*s+dv*c)-bottom;
    // Keep automatic corrections within the clearance envelope used by WP4 anchors.
    if (Math.abs(delta)>.22) return reject("ΔZ "+delta.toFixed(2)+" m exceeds 22 cm. Inspect the road and adjust Z manually.");
    if (Math.abs(delta)<Math.max(.08,3*surface.residual)) return reject("Base already within ground tolerance");
    // A plane can be real even when the predicted object has drifted onto an empty lane.
    const body=points.filter(([u,v,t])=>Math.abs(u)<=l/2 && Math.abs(v)<=w/2 &&
      t-nearbyGround(u,v)>.25 && t-nearbyGround(u,v)<h+.15);
    if (body.length<8 || new Set(body.map(quadrant)).size<2)
      return reject("Too few object points above the ground. Check the box position.");
    const around=points.filter(([u,v,t])=>Math.abs(u)<=l/2+.45 && Math.abs(v)<=w/2+.45 &&
      t-nearbyGround(u,v)>.25 && t-nearbyGround(u,v)<h+.15);
    if (body.length<around.length*.7) return reject("The cluster extends beyond the box. Align XY before changing Z.");
    const lost=body.filter(([, ,t])=>Math.abs(t-z)<=h/2 && Math.abs(t-z-delta)>h/2+.05);
    if (lost.length>body.length*.05) return reject("Changing Z would exclude vehicle points");
    return {accepted:true,reason:"Base at center · ΔZ "+delta.toFixed(2)+" m",center:[x,y,z+delta],yaw:box.yaw_lidar_deg};
  }
  if (!/vehicle\.(car|truck|bus|trailer|construction)/.test(box.nuscenes_category || ""))
    return reject("Only rigid vehicles support geometric fitting");
  const fg=points.filter(([u,v,t])=>t-nearbyGround(u,v)>(surface ? .28 : .48) && t<z+h/2+.2 &&
    Math.abs(u)<=l/2+.62 && Math.abs(v)<=w/2+.62);
  if (fg.length<26) return reject("Too few vehicle points");
  const supports=fg.filter(([u,v])=>Math.abs(u)<=l/2+.05&&Math.abs(v)<=w/2+.05);
  if (supports.length<20 || supports.length<fg.length*.5) return reject("Box does not match the vehicle cluster");
  if (Math.max(...supports.map(p=>p[0]))-Math.min(...supports.map(p=>p[0]))<l*.32)
    return reject("Insufficient visible length to estimate heading");
  const egoU=-x*c-y*s, egoV=x*s-y*c;
  const faceU=Math.sign(egoU),faceV=Math.sign(egoV);
  const useU=Math.abs(egoU)/l>.30*Math.abs(egoV)/w;
  const useV=Math.abs(egoV)/w>.30*Math.abs(egoU)/l;
  function score(dx,dy,a) {
    const C=Math.cos(a),S=Math.sin(a);
    let fit=0,inside=0;
    for (const [u,v] of fg) {
      const U=C*(u-dx)+S*(v-dy),V=-S*(u-dx)+C*(v-dy);
      const ext=Math.hypot(Math.max(0,Math.abs(U)-l/2),Math.max(0,Math.abs(V)-w/2));
      const edge=Math.min(useU?Math.abs(U-faceU*l/2):Infinity,useV?Math.abs(V-faceV*w/2):Infinity);
      fit+=Math.min(.55,ext*2+Math.min(.3,edge)*.55);
      if (ext<.10) inside++;
    }
    return {dx,dy,a,inside,cost:fit/fg.length+.058*Math.hypot(dx,dy)+.12*Math.abs(a)};
  }
  const start=score(0,0,0);
  const tries=[];
  for (let i=-2;i<=2;i++) for (let j=-2;j<=2;j++) for (let k=-2;k<=2;k++)
    tries.push(score(i*.18,j*.18,k*Math.PI/90));
  tries.sort((a,b)=>a.cost-b.cost);
  const coarse=tries[0];
  for (let i=-2;i<=2;i++) for (let j=-2;j<=2;j++) for(let k=-1;k<=1;k++)
    tries.push(score(coarse.dx+i*.045,coarse.dy+j*.045,coarse.a+k*Math.PI/180));
  tries.sort((a,b)=>a.cost-b.cost);
  const best=tries[0];
  if (start.cost-best.cost<.014 || best.inside<start.inside || best.inside<fg.length*.75)
    return reject("No clear improvement in point support");
  if (tries.some(t=>t.cost-best.cost<.009 && Math.hypot(t.dx-best.dx,t.dy-best.dy)>.35))
    return reject("Multiple equally plausible fits");
  const nx=x+c*best.dx-s*best.dy,ny=y+s*best.dx+c*best.dy;
  if (neighbors.some(other=>other.track_id!==box.track_id &&
    Math.hypot(nx-other.center_lidar_xyz[0],ny-other.center_lidar_xyz[1])<
      0.65*(w+other.size_wlh[0])))
    return reject("Another box is too close");
  return {accepted:true,reason:"Fit XY and heading · preserve Z",center:[nx,ny,z],
    yaw:((box.yaw_lidar_deg+best.a*180/Math.PI+540)%360)-180};
}
