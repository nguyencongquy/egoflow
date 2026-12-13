exec(open('inputs.py').read())
import pandas as pd,proposal,v6,v7
out=Path('../Audit_before_V12')
lookup={c['id']:c for c in cases}
base=pd.read_csv(out/'frames.csv')
rows=[]
for k,df in base.groupby('case'):
 c=lookup[k];cat=c['cat'];sc=ds[c['scene']];tr=c['track']
 l,r=df.i.min()-1,df.i.max()+1
 G={i:proxy(raw(i)[0],sc['truth'][tr][i][0]) for i in range(l,r+1)}
 P={i:cloud(i,g) for i,g in G.items() if g}
 u,v=G[l],G[r]
 S=v6.state(u,v,clock(r)-clock(l),cloud(l,u),cloud(r,v),cat)
 for y in predict(sc,tr,cat,l,r,u,v)[0]:
  i=y.frame_index;b=geometry(y);p=cloud(i,b)
  A=proposal.between(b,p,cat,u,v)
  B=v6.measured(b,p,u,v,cat,S,clock(i)-clock(l),A)
  x=A[0] if A[1]=='scan' else None
  w=B[0] if B[1]=='scan' else None
  z=v7.refine(w,p,cat,(u,v)) if w else None
  row=dict(case=k,i=i,status_A=A[1],status_B=B[1],method=y.method_used)
  for name,o in [('raw_auto',b),('fit',x),('v6',w),('replay7',z)]:
   row[name]=evaluate(i,o)[0]
   if o and G[i]:
    q=P[i];m=mask(q,o);n=mask(q,G[i])
    row[name+'_excess']=int((m&~n).sum())
    row[name+'_missing']=int((n&~m).sum())
    loc=local(q[m&n],o)
    if len(loc):
     gaps=np.r_[half(o)-loc.max(0),half(o)+loc.min(0)]
     row[name+'_face']=['+L','+W','+Z','-L','-W','-Z'][np.argmax(gaps)]
     row[name+'_gap']=max(gaps)
  rows.append(row)
f=base.merge(pd.DataFrame(rows),on=['case','i'],validate='1:1')
assert len(f)==1065 and (f.v7==f.replay7).all()
for n in ['V10','V11']:
 path=out.parent/n
 df=pd.read_csv(path/'features.csv').merge(pd.read_csv(path/'answers.csv'),on='idx')
 f=f.merge(df.groupby(['case','i']).ok.max().rename('bank'+n).reset_index(),on=['case','i'],how='left')
cols=['raw_auto','fit','v6','replay7','passed']
f['union']=f[cols+['bankV10','bankV11']].max(axis=1)
f.to_csv(out/'stages.csv',index=False)
for a,b in zip(cols,cols[1:]):
 print(a,b,'gained',sum(f[b]>f[a]),'lost',sum(f[b]<f[a]))
cols+=['union']
t=f.groupby('case')[cols].sum()
print(t.sum(),(t==15).sum())
print(t.loc[['X2','Z116','Z30','Z39']])
print(t[t.union==15].index.tolist())
print(f[f.case.isin(['Z30','Z116'])].groupby(['case','replay7_face']).size())
print(f[f.case.isin(['Z30','Z116'])].groupby('case')[[c for c in f if c.endswith(('_missing','_excess','_gap'))]].median().to_string())
print(f[f.valid.eq(1)&f.emit.eq(0)].status_B.value_counts())
