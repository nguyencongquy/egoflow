import numpy as np, v7
from policy import support,enclosing
rng=np.random.default_rng(203)
def plate(x,y):return np.c_[x.ravel(),y.ravel(),np.zeros(x.size)]
q=(1.,0.,0.,0.)
for grade in [0,.035,-.04]:
 road=plate(*np.meshgrid(np.arange(-6,6,.14),np.arange(-6,6,.14)))
 road[:,2]=grade*road[:,0]+rng.normal(0,.009,len(road))
 body=np.array([(x,y,z) for x in np.arange(-1.8,1.81,.15) for y in [-.75,.75] for z in np.arange(.22,1.6,.18)])
 body[:,2]+=grade*body[:,0]
 seed=((0.,0.,.75),(1.7,3.9,1.8),q)
 p=np.vstack((body,road))
 x=v7.refine(seed,p,'vehicle.car',ablation='ground')
 assert support(x,body).all() and not support(x,road).any()
 assert v7.fit_anchor(x,p,'vehicle.car')[0]==x
 print(grade,'body',support(x,body).sum(),'ground',support(x,road).sum())
b=((0.,0.,.8),(1.6,4,1.6),q)
assert v7.refine(b,np.zeros((0,3)),'vehicle.car') is b
assert v7.surface(np.zeros((3,3)),b) is None
print('empty / sparse fallback OK')
