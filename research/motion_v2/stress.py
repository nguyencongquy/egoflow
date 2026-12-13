from pathlib import Path
# Only perturb input labels. The evaluator keeps the original QC geometry.
s=Path('bench.py').read_text()
a=s.index('def getscan(');b=s.index('from motion import')
s=s[:a]+s[a:b].replace('bx','reference')+s[b:]
a=s.index('    rr = {')
s=s[:a]+'''    reference=bx
    bx={}
    for j,x in reference.items():
        center,size,quat=noise(tup(x),c['track'],j)
        bx[j]=replace(x,center_xyz=center,size_wlh=size,rotation_wxyz=quat)
'''+s[a:]
s=s.replace('if r not in bx:', 'if r not in bx or (l,r)!=(a,h):').replace('    base = tup(x)','    base = tup(x)\n    score("A"+task,l,r,i,base,x.method_used)')
s=s[:s.index('dump("cloud.json"')]+'''dump('stress_runs.json',results)'''
exec(compile(s,'noisy','exec'))
s=Path('checks.py').read_text().replace('"runs.json"','"stress_runs.json"')
s=s[:s.index('dump("checked.json"')]+s[s.index('def summary('):]
s=s[:s.index('S = []')]+'''
S=[]
for m in sorted(set(d['task'] for d in D)):
 for k in ['ALL']+list(C):
  group=[d for d in D if d['task']==m and (k=='ALL' or d['case']==k)]
  S.append(dict(case=k,task=m,**summary(group)))
with open('stress.csv','w') as f:
 w=csv.DictWriter(f,fieldnames=list(S[0]));w.writeheader();w.writerows(S)
dump('stress_frames.json',D)'''
exec(compile(s,'rescore','exec'))
