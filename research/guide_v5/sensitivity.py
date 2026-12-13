import pandas as pd
q=pd.read_csv("qc52.csv").rename(columns={'frame':'i'})
d=pd.read_csv("direct.csv").query("arm=='B' and available==1")
x=d.merge(q,on=['case','i'],suffixes=('_prediction','_reference'),validate='one_to_one')
assert len(x)==316
x['risk']=x['flags'].str.contains('ground|neighbor|sparse')
print(x.groupby('risk').agg({'passed':['sum','size'],'strict':'sum','center':'median','yaw':'median'}))
x.to_csv('sensitivity.csv',index=False)
for name in ['extra','forecast']:
 r=pd.read_csv(name+'.csv')
 if name=='extra':
  print(r.groupby('arm').agg({'case':'size','good':'sum','failed':'sum','complete':'sum'}))
  print(pd.crosstab(*[r[r.arm==a].set_index('case').complete for a in ['V4','V5']]))
 else:
  print(r.groupby([r.case.str[0],r.arm]).agg({'passed':'sum','strict':'sum','i':'size','center':'mean','yaw':'mean'}))
