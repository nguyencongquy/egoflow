from audit import *
def line(r,h):
 best=(0,0,0,0)
 for j in [1,0]:
  for sign in [-1,1]:
   for t in np.arange(-10,10.1,.5):
    a=mul(r,R(t));y=a[:,j]*sign;x=a[:,1-j]
    pos=np.quantile(y,.965);use=(abs(y-pos)<.057)
    if pos<h[j]-.28 or use.sum()<6:continue
    span=np.ptp(x[use]);bins=len(set(np.floor(x[use]/.22)))
    score=(bins+min(20,use.sum())*.15)*min(1,span/1.5)-abs(t)*.08
    best=max(best,(score,t,round(span,1),j))
 return best
if __name__=='__main__':
 for k,i,a,g,h,q,s,z,o,n in frames():
  if a['fit'] and k!='06':
   b=line(q[s&(z>.09)],h);print(k,i,round(b[0],1),*b[1:])
