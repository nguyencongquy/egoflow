from plane import *
from collections import Counter
stats=Counter();gap=0.
for k,i,a,g,h,q,s,z,o,n in frames():
 r=next(r for r in csv.DictReader(open('quality.csv')) if r['case']==k and int(r['frame'])==i)
 b=load('exports/qc-'+k+'.json')['frames'][i]['boxes']
 if not b:
  assert r['state'] in ['outside','insufficient'];stats[r['state']]+=1;continue
 assert len(b)==1
 b=b[0];c=cases[int(k)-1];f=ds[c['scene']]['frames'][i]
 p=np.fromfile(DATA/f['path'],np.float32).reshape(-1,5)[:,:3].astype(float)
 for tf in ['calib','ego']:
  p=np.einsum('ij,nj->ni',Rotation.from_quat(np.roll(f[tf]['rotation'],-1)).as_matrix(),p)+f[tf]['translation']
 l=np.einsum('ij,nj->ni',Rotation.from_quat(np.roll(b['rotation_wxyz'],-1)).inv().as_matrix(),p-b['center_xyz'])
 assert np.isfinite(l).all()
 e=np.array(b['size_wlh'])[[1,0,2]]/2;inside=(abs(l)<=e).all(1);v=l[inside];assert len(v)==int(r['points'])
 gap=max(gap,np.max(np.r_[e-v.max(0),e+v.min(0)]));assert gap<=.00301
 v=mul(p[inside]-g[0],rot(g[2]));u,_,_=floor(k,i,g,h);assert height(v,u).min()>.08
 assert cKDTree(q).query(v)[0].max()<1e-6 and not o[cKDTree(q).query(v)[1]].any()
 stats['boxes']+=1;stats['points']+=len(v);stats['yaw']+=float(r['delta'])!=0;stats[r['reason']]+=1
print(stats,gap)
