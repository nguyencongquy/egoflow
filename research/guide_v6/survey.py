from inputs import *
for cohort in ('0','X','Z'):
 a=[c for c in cases if c['id'].startswith(cohort)]
 print(cohort,len(a))
 for gap in [8,16]:
  spans=[c for c in a if all(i in ds[c['scene']]['truth'][c['track']] for i in range(c['a'],c['a']+gap+1))]
  print(gap,len(spans))
