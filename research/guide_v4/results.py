import pandas as pd
for name in ['direct','tracking']:
 d=pd.read_csv(name+'.csv',dtype={'case':str})
 q=d.pivot(index=['case','i']+(['l'] if name=='tracking' else []),columns='arm',values=['available','emitted','passed','center','yaw','iou'])
 q.columns=['_'.join(x) for x in q.columns]
 q=q.reset_index()
 q['gained']=q.passed_B*(1-q.passed_A)
 q['lost']=q.passed_A*(1-q.passed_B)
 q.to_csv(name+'_paired.csv',index=False)
 for external in [False,True]:
  x=q[q.case.str.startswith('X')==external]
  shared=x[(x.emitted_A*x.emitted_B*x.available_A)==1]
  print(name,external,'rescued',x.gained.sum(),'lost',x.lost.sum(),'common',len(shared))
  print(shared[['center_A','center_B','yaw_A','yaw_B','iou_A','iou_B']].mean())
