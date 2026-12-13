from raw import *
from collections import Counter
state=list(csv.DictReader(open('../labels/quality.csv')))
labels={k:{} for k in boxes};data={};rows=[]
for a in state:
 k=a['case'];j=a['frame'];i=int(j);status=a['state'];c=cases[int(k)-1]
 if j in boxes[k]:
  p,h,g,u,n,r=seed(k,i)
 else:
  s=ds[c['scene']];g=s['truth'][c['track']][i][0];h=half(g);p=local(s['frames'][i],DATA,g,3);u,n=ground(p,h)
 p=p[(abs(p)<h+[1.,.9,.55]).all(1)]
 prev=(abs(p)<=h).all(1)
 pad=np.array([.18,.15,.05]) if k!='06' else np.zeros(3)
 z=height(p,u);sel=(abs(p)<=h+pad).all(1)&(z>.065)
 if k=='03' and i==10:sel&=(p[:,2]>=-h[2])
 if k=='01' and i==16:sel&=(p[:,2]>-h[2]+.14)
 if status in ['outside','insufficient']:sel[:]=False
 a0=np.zeros(3);a1=np.zeros(3);fit=None;dist=None;max0=None;extra=None
 if sel.any():
  r=p[sel];lo=r.min(0);hi=r.max(0);size=hi-lo
  if len(r)<10 or min(size)<.28:status='insufficient'
  else:
   a0=lo-.003;a1=hi+.003
   center=np.array(g[0])+rot(g[2]).dot((a0+a1)/2);wlh=(a1-a0)[[1,0,2]]
   labels[k][j]=dict(center_xyz=center.tolist(),rotation_wxyz=list(g[2]),size_wlh=wlh.tolist(),visibility=status)
   fit=[a0.tolist(),a1.tolist()];dist=round(float(a1[0]-a0[0]),3)
   max0=round(float(h[0]-hi[0]),3)
   incl=((p>=a0)&(p<=a1)).all(1);extra=int((incl&~sel).sum())
   assert incl[sel].all()
   assert np.max(np.abs(np.r_[lo-a0,a1-hi]-.003))<1e-8
 row=dict(case=k,frame=i,state=status,points=int(sel.sum()),old_length=round(float(h[0]*2),3) if j in boxes[k] else None,new_length=dist,old_front_gap=max0,extra_inside=extra)
 rows.append(row)
 data.setdefault(k,[]).append(dict(row=row,old=[(-h).tolist(),h.tolist()] if j in boxes[k] else None,fit=fit,h=h.tolist(),p=np.c_[p,sel].round(5).tolist()))
dump('labels.json',labels);dump('plot.json',data)
with open('quality.csv','w') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print(Counter(x['state'] for x in rows))
print([x for x in rows if x['case']=='03' and x['frame']==17])
print([(x['case'],x['frame'],x['points']) for x in rows if x['state']=='insufficient'])
print('extra',sum(x['extra_inside'] or 0 for x in rows))
