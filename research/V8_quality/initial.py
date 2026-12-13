exec(open("inputs.py").read())
import pandas as pd
f=pd.read_csv('../V8_motion/audit.csv').query('moving and vehicle and valid==1 and emit==1')
lookup={c["id"]:c for c in cases}
pred={(k,i):tup(x) for d in 'XZ' for k,t,l,r,i,arm,x in load(d+'/boxes.json') if arm=='B' and t=='L'}
for e in f.itertuples():
 sc=ds[e.scene];p=raw(e.i)[0];x=pred[e.case,e.i]
 f.loc[e.Index,'gap']=max(gaps(x,p));f.loc[e.Index,'npt']=support(x,p).sum()
print(f.groupby('base')[['gap','npt']].describe().to_string())
print(f.groupby('case')[['base','free','bank']].sum())
