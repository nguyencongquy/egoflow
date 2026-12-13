from PIL import Image, ImageDraw
import numpy as np,json
for idx in range(3):
 im=Image.new('RGB',(1100,14*86),'#102030');d=ImageDraw.Draw(im)
 for a,b in enumerate(sum(json.load(open('plot.json')).values(),[])[idx*28:(idx+1)*28]):
  r=b['row'];x=a%2*550;y=a//2*86;d.rectangle((x,y,x+549,y+85),outline='#445566');d.text((x+2,y+1),r['case']+' / '+str(r['frame']),fill='white')
  p=np.array(b['p']);u=np.array(b['h'])
  for i,j,x0,ww in [(0,1,0,210),(0,2,210,210),(1,2,420,130)]:
   t=min((ww-6)/(2*u[i]+.45),72/(2*u[j]+.25))
   def xy(q):return x+x0+ww/2+t*q[i],y+46-t*q[j]
   for q in p:
    xx,yy=xy(q)
    if x+x0<xx<x+x0+ww and y+5<yy<y+85:d.point((xx,yy),fill='white' if q[3] else '#56708a')
   if b['fit']:
    l,v=b['fit'];xx,yy=xy(l);X,Y=xy(v);d.rectangle((xx,Y,X,yy),outline='#269a84')
 im.save('0'+str(idx+9)+'.png')
