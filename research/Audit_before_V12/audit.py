exec(open('inputs.py').read())
from geometry import min_iou,score_box_pair,ref_row
from policy import enclosing
import pandas as pd
out=Path('../Audit_before_V12')
lookup={c['id']:c for c in cases}
base=pd.read_csv('../V11/before_after.csv')
pred={(x['case'],x['i']):field(x) for x in load('../V11/reviewed_copy.json')}
versions={v:{(x['case'],x['i']):field(x) for x in load('../'+v+'/'+('offline_long' if v.startswith(('V8','V9')) else 'reviewed_copy')+'.json')} for v in ['V8_quality','V9_cluster','V10','V11']}
v7=pd.read_csv('paired.csv').query("task=='L'").set_index(['case','i'])
rows=[]
def details(x,g,p):
 s=_score(x,g)
 m=mask(p,x);n=mask(p,g);common=m&n
 q=local(p[common],x)
 gap=max(np.r_[half(x)-q.max(0),half(x)+q.min(0)]) if len(q) else np.inf
 return dict(xyz=s.xyz_err_m,yaw=s.yaw_err_deg,iou=s.iou_3d,ratio=common.sum()/max(1,m.sum(),n.sum()),gap=gap)
def tests(d):
 return [d['xyz']<=.30,d['yaw']<=5,d['iou']>=min_iou(cat),d['ratio']>=.9,d['gap']<=.10]
for k,df in base.groupby('case'):
 c=lookup[k];cat=c['cat'];sc=ds[c['scene']];tr=c['track']
 l=int(df.i.min()-1);r=l+16
 native={j:sc['truth'][tr][j][0] for j in range(l,r+1)}
 G={j:proxy(raw(j)[0],native[j]) for j in native}
 P={j:cloud(j,g) for j,g in G.items() if g}
 def run(B):return {z.frame_index:tup(geometry(z)) for z in predict(sc,tr,cat,l,r,B[l],B[r])[0]}
 auto=run(G);physical=run(native)
 movement=max(np.linalg.norm(np.subtract(b[0][:2],native[l][0][:2])) for b in native.values())
 for e in df.itertuples():
  i=e.i;x=pred.get((k,i));g=G[i];b=native[i]
  row=dict(case=k,i=i,step=i-l,cat=cat,log=sc['log'],scene=c['scene'],move=movement,valid=int(bool(g)),emit=int(bool(x)),passed=evaluate(i,x)[0],v7=v7.loc[(k,i),'B_pass'])
  assert row['passed']==e.after and row['valid']==e.valid and row['emit']==v7.loc[(k,i),'B_emitted']
  rows.append(row)
  for v,h in versions.items():row[v]=evaluate(i,h.get((k,i)))[0]
  p=cloud(i,b);loc=local(p,b);inside=(abs(loc)<=half(b)).all(1)
  pts=loc[inside&(loc[:,2]>-half(b)[2]+.1)]
  row.update(points=len(pts),invalid_reason='' if g else ('count' if len(pts)<6 else 'extent'))
  ns=_score(physical[i],tup(b))
  row.update(native_auto=int(strict(ns,cat)),native_095=int(ns.iou_3d>=.95))
  if not g:continue
  P[i]=p
  m=mask(p,g)
  row.update(self_ok=int(all(tests(details(g,g,p)))),bias=_score(g,tup(b)).xyz_err_m,ref_iou=_score(g,tup(b)).iou_3d,
    thin=int(min(g[1])<.3),auto_geo=int(strict(_score(auto[i],g),cat)),auto_pass=evaluate(i,auto[i])[0])
  # Leave out the point setting the largest shift in any coordinate.
  jumps=[]
  for ax in range(3):
   w=np.sort(pts[:,ax]);jumps.extend([w[1]-w[0],w[-1]-w[-2]])
  row['single_shift']=max(jumps)/2
  for cut in [5,15]:
   pts2=p[inside&(loc[:,2]>-half(b)[2]+cut/100)]
   h=enclosing(pts2,b)
   if h:h=tup([h[0],np.subtract(h[1],.008),h[2]])
   row['ref'+str(cut)]=int(h is not None and all(tests(details(g,h,p))))
   row['score'+str(cut)]=int(h is not None and x is not None and all(tests(details(x,h,p))))
  if not x:continue
  d=details(x,g,p);t=tests(d)
  assert int(all(t))==e.after
  check=score_box_pair(ref_row(x),ref_row(g),force_full_3d=True)
  row.update(d,full_diff=abs(check.iou_3d-d['iou']),full_flip=int((check.iou_3d>=min_iou(cat))!=t[2]),geo=int(all(t[:3])),tight=int(all(t[3:])),c10=int(check.pass_c10_strict),iou95=int(d['iou']>=.95))
  for name,test in zip(['center','heading','overlap','points_match','faces'],t):row[name]=int(test)
  row['pattern']=''.join(code for code,ok in zip('CYIPF',t) if not ok) or 'PASS'
  row['wide']=int(all(t[:3]) and d['ratio']>=.8 and d['gap']<=.2)
f=pd.DataFrame(rows)
f.to_csv(out/'frames.csv',index=False)
print('replayed',len(f),f.passed.sum())
