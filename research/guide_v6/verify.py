import pandas as pd, numpy as np
def read(p):return pd.read_csv(p+'.csv',dtype={'case':str})
f=read('paired')
ix=pd.concat([read(g+'/index') for g in '0XZ'])
assert len(ix)==ix.track.nunique()==183
ix.to_csv('objects.csv',index=False)
for file,arm,task in [('forecast','damped','P'),('direct','B','I'),('fits',None,None)]:
 a=read('../guide_v5/'+file)
 if arm:a=a[a.arm==arm].assign(task=task)
 else:a=a.rename(columns={'mode':'task','after':'passed','xyz1':'center'})
 g=a.merge(f,on=['case','task','i'],how='left',validate='one_to_one')
 print(file,len(g),'pass mismatch',sum(g.passed!=g.A_pass),'center mismatch',sum(~np.isclose(g.center,g.A_center,equal_nan=True)))
assert (f[f.task=='clean'].B_center==0).all()
def stats(k,g):
 m=g[(g.valid==1)&(g.A_emitted==1)&(g.B_emitted==1)]
 print(k,len(g),int(g.valid.sum()),len(m),g[['A_pass','B_pass','C_pass','A_strict','B_strict']].sum().tolist(),m[['A_center','B_center','A_yaw','B_yaw','A_iou','B_iou']].mean().round(4).tolist(), 'lost',sum(g.B_pass<g.A_pass))
for k,g in f.groupby('task'):stats(k,g)
for k,g in f[f.task=='P'].groupby('step'):stats(k,g)
g=f[f.task=='P'].groupby(['case','l','r'])
print('4-prefix',g[['A_pass','B_pass','A_strict','B_strict']].min()[g.size()==4].sum().to_dict())
f[f.A_pass!=f.B_pass].to_csv('changes.csv',index=False)
