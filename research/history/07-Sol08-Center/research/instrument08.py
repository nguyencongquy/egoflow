"""Generate an offline copy with immutable stage metrics and optional switches."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def generate():
    code=(ROOT/"candidate/registration07.py").read_text()
    def sub(a,b):
        nonlocal code
        assert code.count(a)==1,a
        code=code.replace(a,b)
    sub("from lidar_tracking", "from association08 import robust_selection, axial_seeds\nfrom lidar_tracking")
    sub("audit=None, corridor=False)", "audit=None, corridor=False, mode='baseline', directional_dt=None, hold=None)")
    sub("    if len(roi)>420:", "    if audit is not None:\n        audit['roi_before_sampling']=roi.copy()\n    if len(roi)>420:")
    sub("    costs,_,_=search(coarse_xy,coarse_y)", "    costs,coarse_evidence,coarse_support=search(coarse_xy,coarse_y)")
    sub("    bests=np.argsort(costs)[:5]", """    bests=np.argsort(costs)[:5]
    if mode=='diverse':
        order=np.argsort(costs)
        separated=[]
        for j in order:
            if all(np.linalg.norm(coarse_xy[j]-coarse_xy[k])>=1. for k in separated):
                separated.append(int(j))
            if len(separated)==5:
                break
        bests=np.asarray((separated+[j for j in order if j not in separated])[:5])
    if mode.startswith('rail') and directional_dt and corridor:
        extra_xy=axial_seeds(base,yaw,directional_dt)
        extra_y=np.repeat(yaw,len(extra_xy))
        axis=np.array([-math.sin(yaw),math.cos(yaw)])
        same=np.flatnonzero((abs(coarse_y-yaw)<1e-7)&(np.linalg.norm(coarse_xy-base[:2],axis=1)>.1))
        remove=same[np.argsort(abs((coarse_xy[same]-base[:2])@axis),kind='stable')[:len(extra_xy)]]
        keep=np.ones(len(coarse_xy),bool)
        keep[remove]=False
        if len(remove)<len(extra_xy):
            idx=np.linspace(0,len(extra_xy)-1,len(remove),dtype=int)
            extra_xy,extra_y=extra_xy[idx],extra_y[idx]
        extra_cost,extra_evidence,extra_support=search(extra_xy,extra_y)
        coarse_xy=np.concatenate((coarse_xy[keep],extra_xy))
        coarse_y=np.r_[coarse_y[keep],extra_y]
        costs=np.r_[costs[keep],extra_cost]
        coarse_evidence=np.r_[coarse_evidence[keep],extra_evidence]
        coarse_support=np.r_[coarse_support[keep],extra_support]
        bests=np.argsort(costs)[:5]""")
    sub("cost=cost,support=support", "cost=cost.copy(),support=support,evidence=evidence,coarse_evidence=coarse_evidence,coarse_support=coarse_support")
    sub("    if template is not None and len(template)>=10:", "    template_matches={}\n    if template is not None and len(template)>=10:")
    sub("            if len(surface)>=8:", "            template_matches[j]=int(len(surface))\n            if len(surface)>=8:")
    sub("    best=min(finalists,key=lambda j:cost[j])", """    best=min(finalists,key=lambda j:cost[j])
    if audit is not None:
        audit.update(cost_post=cost.copy(),template_matches=template_matches,legacy_winner=best)
    if mode in ('rank','guard','rail','rail_guard','fixed'):
        best,cost,parts,permit=robust_selection(pos,ang,cost,evidence,support,roi,template,center,w,l,
                                               sensor,finalists,best,yaw,mode,hold)
        if audit is not None:
            audit.update(selection=parts,winner=best)
        if mode=='fixed' and parts.get('winner') is not None:
            finalists=list(parts['candidates'])
        if not permit:
            return box,False,'association_guard',0.0,int(support[best])""")
    sub("    psi=float(ang[best]-yaw)", "    psi=float(ang[best]-yaw)\n    if audit is not None:\n        audit.update(pose_z=float(center[2]),dimensions=np.array([w,l,h]), input_q=box['rotation_wxyz'])")
    (ROOT/"candidate/registration08.py").write_text(code)
if __name__=="__main__":
    generate()
