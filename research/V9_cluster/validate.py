exec(open('inputs.py').read())
from pathlib import Path
import pandas as pd,json
dest=Path('../V9_cluster')
source={(o['case'],o['i']):field(o) for o in load('../V8_quality/offline_long.json')}
edits={(o['case'],o['i']) for o in load('../V8_quality/patch.json')}
copy={(o['case'],o['i']):field(o) for o in load(dest/'offline_long.json')}
assert source.keys()==copy.keys()
diff={k for k in source if source[k]!=copy[k]}
assert diff=={(o['case'],o['i']) for o in load(dest/'patch.json')}
assert not diff&edits
v7=pd.read_csv('paired.csv').query('task=="L"')
lookup={c["id"]:c for c in cases}
results=[]
for k,d in v7.groupby('case'):
 c=lookup[k];tr=c['track'];sc=ds[c['scene']];cat=c['cat']
 G={i:proxy(raw(i)[0],sc['truth'][tr][i][0]) for i in d.i}
 P={i:cloud(i,g) for i,g in G.items() if g}
 for e in d.itertuples():
  i=e.i;before=int(e.B_pass or (k,i) in edits);ok=evaluate(i,copy.get((k,i)))[0]
  assert ok>=before
  if (k,i) in diff:assert ok and not e.B_pass and G[i]
  if before:assert copy[k,i]==source[k,i]
  results.append(dict(case=k,i=i,before=before,after=ok))
f=pd.DataFrame(results)
print('copy count',len(copy),'diff',len(diff),'positions',len(f))
print('frame passes',f[['before','after']].sum().to_dict(),'whole',f.groupby('case')[['before','after']].min().sum().to_dict())
print('protected intact',sum(f.before))
