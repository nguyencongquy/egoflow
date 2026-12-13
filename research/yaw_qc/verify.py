from config import *
from plane import floor
from collections import Counter
stats=Counter();gap=0.
for k,seq in load('plot.json').items():
 c=cases[int(k)-1];sc=ds[c['scene']]
 for a in seq:
  i=a['row']['frame'];r=a['row'];b=load('exports/qc-'+k+'.json')['frames'][i]['boxes']
  if not b:assert not a['fit'];stats[r['state']]+=1;continue
  assert len(b)==1
  g=sc['truth'][c['track']][i][0]
  if k!='06':g=[boxes[k][str(i)][name] for name in ('center_xyz','size_wlh','rotation_wxyz')]
  h=half(g)
  b=b[0];f=sc['frames'][i]
  p=np.fromfile(DATA/f['path'],np.float32).reshape(-1,5)[:,:3].astype(float)
  for tf in ['calib','ego']:
   p=np.einsum('ij,nj->ni',rot(f[tf]['rotation']),p)+f[tf]['translation']
  l=mul(p-b['center_xyz'],rot(b['rotation_wxyz']));assert np.isfinite(l).all()
  e=np.array(b['size_wlh'])[[1,0,2]]/2;inside=(abs(l)<=e).all(1);v=l[inside];assert len(v)==int(r['points'])
  gap=max(gap,np.max(np.r_[e-v.max(0),e+v.min(0)]));assert gap<=.00301
  v=mul(p[inside]-g[0],rot(g[2]));u,_,_=floor(k,i,g,h);assert height(v,u).min()>.08
  for key,track in sc['truth'].items():
   if key==c['track'] or i not in track:continue
   m=track[i][0]
   assert not (abs(mul(p[inside]-m[0],rot(m[2])))<=half(m)).all(1).any(),(k,i,key)
  stats['boxes']+=1;stats['points']+=len(v)
print(stats,gap)
