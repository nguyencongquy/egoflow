exec(open('inputs.py').read())
import pandas as pd,json
d=Path('../V11')
f=pd.read_csv(d/'features.csv');pool=load(d/'boxes.json')
lookup={c['id']:c for c in cases}
for (k,i),g in f.groupby(['case','i']):
 sc=ds[lookup[k]['scene']]
 xs=[tup(pool[idx]) for idx in g.idx]
 p=cloud(i,xs[0])
 masks=np.array([mask(p,x) for x in xs],dtype=np.int32)
 counts=masks.sum(1)
 common=np.einsum('ij,kj->ik',masks,masks)
 overlap=common/np.maximum.outer(counts,counts)
 assert np.allclose(g.x39,overlap[:,0]) and np.allclose(g.x40,overlap.mean(1))
 assert np.allclose(g.x41,(overlap>.90).mean(1)) and np.allclose(g.x42,counts/counts[0])
print('Verified integer intersections',len(f))
