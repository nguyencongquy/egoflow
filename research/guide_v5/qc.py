exec(open('audit.py').read().split('track = []')[0])
from motion import ground
from collections import Counter
from PIL import Image,ImageDraw
Q=[];panels=[]
for c in cases:
 if not c['id'].startswith('X'):continue
 sc=ds[c['scene']];tr=c['track'];a=c['a'];cat=c['cat'];h=sc['truth'][tr]
 im=Image.new('RGB',(9*152,300),'#0e1b28');draw=ImageDraw.Draw(im)
 for i in range(a,a+9):
  b=h[i][0];p=cloud(i,b);g=proxy(p,b);q=local(p,b);rawmask=mask(p,b)
  near=np.zeros(len(p),bool)
  for t,seq in sc['truth'].items():
   if t!=tr and i in seq and np.linalg.norm(np.subtract(seq[i][0][0],b[0]))<18:near|=mask(p,seq[i][0])
  v=p-np.array(b[0]);v[:,2]=p[:,2]
  u=ground(v,b[0][2]-.25*b[1][2]);road=np.zeros(len(p),bool)
  if u is not None:road=abs(v[:,2]-v[:,0]*u[0]-v[:,1]*u[1]-u[2])<=.08
  m=mask(p,g) if g else np.zeros(len(p),bool)
  points=int(m.sum());flag=[]
  if not g:flag.append('missing')
  if points<12:flag.append('sparse')
  if (m&near).any():flag.append('neighbor')
  if u is None:flag.append('no_plane')
  elif (m&road).any():flag.append('ground')
  # Check an independent line direction on visible surfaces, never overwrite yaw.
  e=None
  if g and not cat.startswith('human'):
   from motion import side
   w=q[m&~near&~road].copy();w[:,2]+=half(b)[2]
   if len(w)>=12 and np.ptp(w[:,0])>=1.65:
    e=float(np.rad2deg(side(w,20)))
   if not e:flag.append('axis_unverified')
   elif abs(e)>5:flag.append('axis_disagrees')
  else:flag.append('axis_unverified')
  Q.append(dict(case=c['id'],scene=c['scene'],track=tr,frame=i,category=cat,n=points,raw=int(rawmask.sum()),neighbor=int((m&near).sum()),ground=int((m&road).sum()) if u is not None else '',side_delta=e,flags='|'.join(flag) or 'screen_only'))
  X=(i-a)*152+76;scale=135/(b[1][1]+1.0)
  draw.text((X-70,3),f"F{i}   n={points}",fill='white')
  for ax,Y in [(1,84),(2,215)]:
   for j in np.where((abs(q)<half(b)+.5).all(1))[0]:
    x=X+q[j,0]*scale;y=Y-q[j,ax]*scale
    if abs(y-Y)>60:continue
    col='#ff6363' if near[j] else '#f6ad46' if road[j] else '#bdf6ff' if m[j] else '#536583'
    draw.ellipse((x-1,y-1,x+1,y+1),fill=col)
   if g:
    w=q[m];draw.rectangle((X+min(w[:,0])*scale,Y-max(w[:,ax])*scale,X+max(w[:,0])*scale,Y-min(w[:,ax])*scale),outline='#00d6ad')
  draw.text((X-72,281),' '.join(f[:3] for f in flag),fill='#f4bc79')
 Path('sheets').mkdir(exist_ok=True)
 im.save("sheets/"+c['id']+".png")
save('qc52',Q)
print(len(Q),Counter(t for r in Q for t in r['flags'].split('|')))
