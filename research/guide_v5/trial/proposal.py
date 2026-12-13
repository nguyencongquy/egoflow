"""V5 preview. No access to reference data, IDs or scene lists."""
from policy import *
import policy as v4

def suggest(b,p,cat):
    x,reason=v4.suggest(b,p,cat)
    if reason!='Xem bản fit':return b,reason
    m,n=support(b,p),support(x,p)
    if (m&n).sum()<.6*n.sum() or delta(x,b)[0]>.5:
        return b,'Chọn lại cụm, giữ mốc'
    return x,reason

def between(b,p,cat,left,right):
    x,reason=v4.between(b,p,cat,left,right)
    # Conservative fallback when scans are sparse and both anchors give
    # nearly the same orientation. Keep only measured support, never synthesize.
    if reason!='scan':return x,reason
    d,a=delta(left,right)
    if a>6 or d>2.5 or cat.startswith('human'):return x,reason
    inside=support(x,p)
    if inside.sum()>=60 or delta(b,x)[0]<.35:return x,reason
    q=local_xyz(p,b)
    take=(abs(q)<=half(b)+[.18,.13,.12]).all(1)&(q[:,2]>-half(b)[2]-.05)
    y=enclosing(p[take],b)
    if y is None or take.sum()<8:return x,reason
    if (take&inside).sum()<.55*inside.sum() or (take&inside).sum()<.7*take.sum():return x,reason
    if delta(y,b)[0]<.20 and delta(x,b)[0]>.55:return y,'scan'
    return x,reason

def guide(b,cat,start,end,clock,cloud):
    r,why,t=v4.guide(b,cat,start,end,clock,cloud)
    if r<start+2:return r,why,t
    seed=cloud(start,b)
    n0=support(b,seed).sum()
    # Compare reverse tracking with forward guesses before asking for a second click.
    # No labels or sensors past the forward search boundary.
    candidates=range(r,start+1,-1)
    for j in candidates:
        cand=t[j-start-1]['box']
        if cand is None:continue
        last=cand;ok=True
        for i in range(j-1,start-1,-1):
            fwd=b if i==start else t[i-start-1]['box']
            if fwd is None:ok=False;break
            p=cloud(i,last)
            if i==j-1:x,s=refine(last,p,cat)
            else:x,s=advance(prev,last,clock(i+2)-clock(i+1),clock(i+1)-clock(i),cat,p)
            tol=.4 if n0<35 else .85
            if s!='scan' or delta(x,fwd)[0]>tol or delta(x,fwd)[1]>10:
                # Slow/sparse tracks can be checked by local surface agreement.
                seedp=cloud(i+1,last)
                fixed,ratio=persistent(last,seedp[support(last,seedp)],p,cat)
                if fixed is None or ratio<.52 or delta(fixed,fwd)[0]>.38:
                    ok=False;break
                x=fixed
            prev,last=last,x
        if ok:return j,why if j==r else 'Rút ngắn sau khi kiểm ngược',t
    return start+1,'Kiểm tra thủ công, bám ngược chưa khớp',t
