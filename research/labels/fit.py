from lab import *
from geometry import _score
from n1_02b.contract import yaw_from_quat
pr=load('proposals.json')
def state(id,i):
 if (id,i) in [('05',4),('05',5),('07',17)]:return 'outside'
 if (id,i) in [('05',6),('07',16)]:return 'insufficient'
 if id=='05' and i in [2,3,7,8]:return 'heavy'
 if (id=='01' and i in [13,14,15,16,17,18,19]) or id in ['02','05'] or (id=='04' and i<=25) or (id=='07' and i in [15,18]):return 'partial'
 return 'full'
def refine(id,i,g,p):
 h=half(g);z,n,q,cond=ground(p,g)
 ok=z is not None and n>=30 and q>=3 and cond<10
 u,v,_=pr[f'{id}-{i}'];w=0.;dh=0
 if id=='01':
  u,v=.02,0
 elif id=='02':
  u,v={20:(0,0),21:(.21,-.07),22:(.21,-.07),23:(0,-.02)}[i]
 elif id=='03':
  u,v={16:(-.055,-.03),17:(-.21,-.04),19:(-.27,0)}.get(i,(0,0))
  w=max(-h[2]+p[(abs(p)<h).all(1),2].max()+.014,z+.045) if ok else 0.
 elif id=='04':
  u,v={21:(0,0),22:(-.09,0),25:(-.085,0)}.get(i,(0,0))
  w=min(z+.045,0) if ok else 0
 elif id=='05':u=v=0
 elif id=='06':
  u=v=0;w=z+.01 if ok else 0
 elif id=='07':
  u,v={19:(0,.047),21:(.11,0),22:(.12,0),23:(.05,0),26:(0,.05),27:(0,.07),28:(0,.11),29:(0,.095)}.get(i,(0,0))
  w=z+.012 if ok else 0
 elif id=='08':
  # Side projections include mirrors. Do not pull the body toward either mirror.
  u,v=({15:0,17:.035,19:.045}.get(i,0)),(.05 if 20<=i<=26 else 0)
  dh=-.12
  w=z+dh/2 if ok else 0
 d=np.round([u,v,w],3)
 b=(tuple(g[0]+rot(g[2]).dot(d)),tuple(np.array(g[1])+[0,0,dh]),g[2])
 return b,d,dict(plane=z,inliers=n,quadrants=q,condition=cond,used_z=bool(w))
def analyze():
 rows=[];boxes={};lines={}
 for id,i,g,p,fr,sc,c in frames():
  st=state(id,i);b,d,qa=refine(id,i,g,p);use=st not in ['outside','insufficient']
  orig=(np.abs(p)<=half(g)).all(1);new=(np.abs(p-d)<=half(b)).all(1) if use else np.zeros(len(p),bool)
  if use:boxes.setdefault(id,{})[i]=dict(**ref_row(b),visibility=st)
  lost=p[orig&~new];near=p[(abs(p-d)<half(b)+[.2,.2,.1]).all(1)&~new&(p[:,2]>-half(b)[2]+d[2]+.20)]
  rows.append(dict(case=id,frame=i,scene=c['scene'],instance=c['track'],state=st,raw_ref=int(sum(orig)),raw_new=int(sum(new)),added=int(sum(new&~orig)),lost=int(len(lost)),lost_above_base_20cm=int(sum(lost[:,2]>-half(g)[2]+.20)),near_shell=int(len(near)),dx=d[0],dy=d[1],dz=d[2],iou=round(_score(b,g).iou_3d,4) if use else '',**qa))
  if use and (len(lost) or len(near)>6):
   print(id,i,'lost',len(lost),'nonfloor',rows[-1]['lost_above_base_20cm'],'rem',len(near),'added',rows[-1]['added'])
  lines.setdefault(id,[]).append((i,g,p,fr,b,d,st))
 dump('labels.json',boxes)
 with open('quality.csv','w') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 return lines
if __name__=='__main__':analyze()
