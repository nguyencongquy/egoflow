s=open('orig.py').read().replace('for c in cases:', '''from motion import forecast,refine
def adapt(task,l,r,i,x):
 base=tup(x);cat=c['cat']
 if task in ('Studio','CV'):
  ts=lambda j:fr[j].timestamp_us/1e6
  base=forecast(tup(bx[l]),tup(bx[r]),ts(r)-ts(l),ts(i)-ts(r),cat)
  score(task,l,r,i,base,'damped')
 elif task=='Hold':score(task,l,r,i,base,'hold')
 p=scan(str(DATA/sc['frames'][i]['path']),tuple((tuple(sc['frames'][i][z]['rotation']),tuple(sc['frames'][i][z]['translation'])) for z in ['calib','ego']))[0]
 near=p[np.sum((p[:,:2]-base[0][:2])**2,axis=1)<15**2]
 new,why=refine(base,near,cat)
 score(task if task in ('Gap','I') else 'T'+task,l,r,i,new,why)
for c in cases:''').replace("score('I' if (l,r)==(a,h) else 'Gap',l,r,x.frame_index,tup(x),x.method_used)","adapt('I' if (l,r)==(a,h) else 'Gap',l,r,x.frame_index,x)").replace('score(task,a,last,x.frame_index,tup(x),x.method_used)','adapt(task,a,last,x.frame_index,x)').replace("score('Studio',l,j,x.frame_index,tup(x),x.method_used)","adapt('Studio',l,j,x.frame_index,x)")
open('bench.py','w').write(s)
