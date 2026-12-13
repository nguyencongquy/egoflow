import pandas as pd
def read(f):return pd.read_csv(f+'.csv',dtype={'case':str})
for name in ('tracking','direct'):
 s=read(name); print(name)
 print(s.groupby([s.case.str.startswith('X'),'arm']).sum(numeric_only=True)[[x for x in ['available','emitted','passed','strict','neighbor'] if x in s]])
 q=s.pivot(index=['case','l','i'] if name=='tracking' else ['case','i'],columns='arm',values='passed').reset_index()
 print(q[q.A>q.B].groupby('case').size())
print(read('margin').groupby([read('margin').case.str.startswith('X'),'initial'])[['A','B']].agg(['sum','size']))
