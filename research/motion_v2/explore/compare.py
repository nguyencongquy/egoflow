import json,csv
from collections import Counter
A=json.load(open('../../bench_yaw/checked.json'));B=json.load(open('checked.json'))
def key(x):return (x['case'],x['task'].removeprefix('T'),x['left'],x['right'],x['frame'])
old={key(x):x for x in A}
assert len(old)==len(A)
for mode in ['I','Gap','Studio','CV','TStudio','TCV','THold']:
 print(mode)
 for case in ['ALL']+[f'{j:02d}' for j in range(1,9)]:
  y=[x for x in B if x['task']==mode and (case=='ALL' or x['case']==case) and x['strict']!=None]
  if not y:continue
  x=[old[key(z)] for z in y]
  def desc(r):return ' '.join(str(sum(d[t] for d in r)) for t in ['strict','pass_both'])+' '+' '.join(f"{sum(d[t] for d in r)/len(r):.2f}" for t in ['xyz','yaw','recall','iou'])
  print(case,len(y),desc(x),'->',desc(y),'lost',sum(a['pass_both']>b['pass_both'] for a,b in zip(x,y)),Counter(d['mode'] for d in y).most_common(3))
