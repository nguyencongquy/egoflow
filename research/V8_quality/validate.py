exec(open('inputs.py').read())
from pathlib import Path
import pandas as pd,json
dest=Path('../V8_quality')
source={(k,i):tup(z) for part in 'XZ' for k,t,l,r,i,arm,z in load(part+'/boxes.json') if arm=='B' and t=='L'}
copy={(o['case'],o['i']):field(o) for o in load(dest/'offline_long.json')}
assert source.keys()==copy.keys()
diff={k for k in source if source[k]!=copy[k]}
assert len(diff)==12
v7=pd.read_csv('paired.csv').query('task=="L"')
lookup={c["id"]:c for c in cases}
results=[]
for k,d in v7.groupby('case'):
 c=lookup[k];tr=c['track'];sc=ds[c['scene']];cat=c['cat']
 G={i:proxy(raw(i)[0],sc['truth'][tr][i][0]) for i in d.i}
 P={i:cloud(i,g) for i,g in G.items() if g}
 for e in d.itertuples():
  i=e.i;ok=evaluate(i,copy.get((k,i)))[0]
  assert ok>=e.B_pass
  if (k,i) in diff:assert ok and not e.B_pass and G[i]
  if e.B_pass:assert copy[k,i]==source[k,i]
  results.append(dict(case=k,i=i,before=e.B_pass,after=ok))
f=pd.DataFrame(results)
print('copy count',len(copy),'diff',len(diff),'positions',len(f))
print('frame passes',f[['before','after']].sum().to_dict(),'whole',f.groupby('case')[['before','after']].min().sum().to_dict())
print('protected intact',sum(f.before))
