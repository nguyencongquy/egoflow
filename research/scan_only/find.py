import numpy as np,json
from scipy.spatial import cKDTree
from PIL import Image
from pathlib import Path
a=np.array(Image.open('/var/folders/xh/8s6_kp0d72g2yjn0yydgyd1h0000gn/T/TemporaryItems/NSIRD_screencaptureui_F1f1tZ/Screenshot 2026-12-13 at 08.04.06.png').convert('RGB'))
d=json.loads(Path('../labels/QC.html').read_text().split('const D=')[1].split(',$=')[0])
white=np.argwhere(a.min(2)>180)[:,::-1];scores=[]
for k,ls in d.items():
 for f in ls:
  if 'fit' not in f['lines']:continue
  pp=np.array(f['p']);corn=np.array(f['lines']['fit']);pts=pp[pp[:,3]==1,:3];cand=[]
  for j in [1,2]:
   right=[208,236][j-1];low=[245,598][j-1];height=[207,198][j-1]
   z=height/np.ptp(corn[:,j])
   xy=(pts[:,[0,j]]-corn[:,[0,j]].max(0))*[z,-z]+[right+1.6,low-height+1.6]
   cand.extend(xy[xy[:,0]>=-2])
  if len(cand)<3:continue
  sc=np.mean(np.minimum(cKDTree(cand).query(white)[0],20))+np.mean(np.minimum(cKDTree(white).query(cand)[0],20))
  scores.append((round(float(sc),2),k,f['f'] if 'f' in f else f['r']['frame'],len(cand)))
print(sorted(scores)[:8])
