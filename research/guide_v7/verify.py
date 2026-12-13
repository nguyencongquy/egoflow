import pandas as pd, numpy as np
def read(p):return pd.read_csv(p+'.csv',dtype={'case':str})
f=read('paired')
ix=pd.concat([read(g+'/index') for g in '0XZ'])
assert len(ix)==ix.track.nunique()==183
ix.to_csv('objects.csv',index=False)
k=['case','task','l','r','i']
a=read('../guide_v6/paired')
z=f.merge(a,on=k,validate='one_to_one',suffixes=('_new','_ref'))
assert len(z)==len(a)==len(f)
for col in ['pass','emitted','center','strict','yaw','iou']:
 assert np.allclose(z['A_'+col+'_new'],z['B_'+col+'_ref'],equal_nan=True,atol=1e-8,rtol=1e-8),col
assert read('../guide_v6/objects').equals(ix.reset_index(drop=True))
print('V6 matches',len(z),'paired rows across',len(ix),'IDs')
assert (f[f.task=='clean'].B_center==0).all()
def stats(k,g):
 m=g[(g.valid==1)&(g.A_emitted==1)&(g.B_emitted==1)]
 print(k,len(g),int(g.valid.sum()),len(m),g[['A_pass','B_pass','C_pass','A_strict','B_strict']].sum().tolist(),m[['A_center','B_center','A_yaw','B_yaw','A_iou','B_iou']].mean().round(4).tolist(), 'lost',sum(g.B_pass<g.A_pass))
for k,g in f.groupby('task'):stats(k,g)
for k,g in f[f.task=='P'].groupby('step'):stats(k,g)
g=f[f.task=='P'].groupby(['case','l','r'])
print('4-prefix',g[['A_pass','B_pass','A_strict','B_strict']].min()[g.size()==4].sum().to_dict())
f[f.A_pass!=f.B_pass].to_csv('changes.csv',index=False)
