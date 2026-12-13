from PIL import Image,ImageDraw
import numpy as np,json,sys
for k,seq in json.load(open(sys.argv[1])).items():
 w=490;h=156
 im=Image.new('RGB',(2*w,((len(seq)+1)//2)*h),'#102030');d=ImageDraw.Draw(im)
 for a,b in enumerate(seq):
  r=b['row'];x=a%2*w;y=a//2*h;d.rectangle((x,y,x+w-1,y+h-1),outline='#445566');d.text((x+5,y+3),str(r['frame'])+' '+str(r['points'])+' '+str(r.get('delta','')),fill='white')
  p=np.array(b['p']);u=np.array(b['h'])
  for i,j,x0,ww in [(0,1,0,240),(0,2,244,244)]:
   t=min(ww/(2*u[i]+.8),130/(2*u[j]+.65))
   def xy(q):return x+x0+ww/2+t*q[i],y+86-t*q[j]
   for q in p:
    xx,yy=xy(q)
    if x+x0<xx<x+x0+ww and y+15<yy<y+h:
     d.point((xx,yy),fill='white' if q[3] else '#6f8fa8')
   if b['fit']:
    l,v=b['fit'];xx,yy=xy(l);X,Y=xy(v);d.rectangle((xx,Y,X,yy),outline='#29aa91')
 im.save(k+'.png')
