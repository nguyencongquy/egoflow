import numpy as np
from policy import local_xyz, enclosing,rot
from motion import ground,yaw,turn,quat_from_yaw

def strips(a,b,ts,cat,read):
    if not ('truck' in cat or 'bus' in cat):return None
    A=np.array(a[0]);B=np.array(b[0])
    angle=turn(yaw(b[2])-yaw(a[2]))
    if abs(angle)>.22:return None
    bus='bus' in cat
    length=12. if bus else max(6.5,a[1][1],b[1][1])
    w=2.65
    # Heading-aligned stations form a larger search region than the visible endpoint centers.
    axis=rot(b[2])[:,0];axis[2]=0;axis=axis/np.linalg.norm(axis)
    span=np.dot(B-A,axis)
    if span<0:axis=-axis;span=-span
    if abs(np.cross(axis,B-A)[2])>4:return None
    grid=np.arange(-length*.5,span+length*.5+.1,.35)
    sheets=[]; cache=[]
    for i,t in enumerate(ts):
        o=A+(B-A)*t
        p=read(i,o,span*.55+length+9)
        v=p-o;v[:,2]=p[:,2]
        floor=ground(v,o[2]-.2*min(2.4,max(a[1][2],b[1][2])))
        height=p[:,2]-(v[:,0]*floor[0]+v[:,1]*floor[1]+floor[2] if floor is not None else o[2]-1.5)
        pts=p[(height>.115)&(height<(4.25 if bus else 3.55))]
        best=np.full(len(grid),-1e4); boxes=[None]*len(grid)
        # Search transverse offsets. Score returns at side panels and front or rear, penalize overflow.
        for h in {yaw(b[2]),yaw(a[2])+angle*t}:
            q=local_xyz(pts,(tuple(o),b[1],quat_from_yaw(h)))
            for off in np.arange(-1.6,1.61,.20):
                keep=abs(q[:,1]-off)<w/2+.045
                if keep.sum()<6:continue
                u=q[keep];cloud=pts[keep]
                x=u[:,0]+span*t
                for j,z in enumerate(grid):
                    if abs(z-span*t)>length*.65+span*.39:continue
                    sel=abs(x-z)<length*.5
                    n=sel.sum()
                    if n<6:continue
                    dx,dy,dz=np.ptp(u[sel],axis=0)
                    if min(dx,dy,dz)<.1:continue
                    score=np.log(n)+1.4*dx/length+.3*dy/w+.3*dz/3-.32*abs(off)-.12*abs(z-span*t)
                    if score>best[j]:
                        best[j]=score;boxes[j]=enclosing(cloud[sel],(tuple(o),b[1],quat_from_yaw(h)))
        sheets.append(best);cache.append(boxes)
    # Global monotone progress DP. Stop is allowed. Use separate entry and exit costs for partial anchors.
    def solve(direction):
        order=list(range(len(ts)))[::direction]
        vals=np.maximum(-8.,sheets[order[0]])*.2-abs(grid-span*ts[order[0]])*.30
        back=[]
        for i,k in zip(order,order[1:]):
            dt=abs(ts[k]-ts[i]);ds=(grid[None,:]-grid[:,None])*direction
            cost=.25*abs(ds-span*dt)+2*np.maximum(0,-ds-.15)+1.5*np.maximum(0,ds-2*span*dt-1.)
            m=vals[:,None]-cost
            back.append(m.argmax(0))
            vals=m.max(0)+np.maximum(-8.,sheets[k])
        path=[int(vals.argmax())]
        for link in back[::-1]:path.append(int(link[path[-1]]))
        return path[::-1] if direction==1 else path
    fw,bw=solve(1),solve(-1)
    return [(cache[i][j] if abs(grid[j]-grid[bw[i]])<.8 else None,cache[i][j],cache[i]) for i,j in enumerate(fw)]
