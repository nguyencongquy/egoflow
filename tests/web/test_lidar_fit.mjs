import test from 'node:test';
import assert from 'node:assert/strict';
import {fitLidarBox} from '../../frontend/src/studio/lidar-fit.js';
import {getClassColor} from '../../frontend/src/studio/state.js';

const box={center_lidar_xyz:[10,0,1.15],size_wlh:[2,4,2],yaw_lidar_deg:0,nuscenes_category:'vehicle.car'};
const road=[];
for(let i=-18;i<=18;i++) for(let j=-13;j<=13;j++)
  road.push([10+i*.2,j*.2,.012*i+.004*j]);
const body=Array.from({length:60},(_,i)=>[8.2+i*.06,.9,.8]);
test('ground needs both local support and object returns',()=>{
  assert.equal(fitLidarBox(box,road,[],true).accepted,false);
  assert.equal(fitLidarBox(box,body,[],true).accepted,false);
  const fit=fitLidarBox(box,road.concat(body),[],true);
  assert(fit.accepted,fit.reason);
  assert(Math.abs(fit.center[2]-1)<1e-6);
  assert.deepEqual(fit.center.slice(0,2),[10,0]);
  assert.equal(fit.yaw,0);
  assert.equal(fitLidarBox({...box,center_lidar_xyz:[10,0,1.35]},road.concat(body),[],true).accepted,false);
});
test('different classes use distinct colors',()=>{
 const names=['car','truck','bus.rigid','bus.bendy','motorcycle','bicycle','trailer'];
 assert.equal(new Set(names.map(n=>getClassColor('vehicle.'+n))).size,names.length);
});
