import json
from pathlib import Path
from PIL import Image
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
data=json.loads(Path('DEMO_OFFLINE_VI.html').read_text().split('const D=')[1].split(', $=')[0])
fig,axs=plt.subplots(7,4,figsize=(12,9))
for row,(id,ix) in enumerate([('04',[21,23,26,29]),('06',[19,21,23,25]),('08',[13,18,23,29]),('05',[3,4,5,6]),('03',[10,12,15,19]),('07',[19,20,24,29]),('01',[12,14,16,19])]):
 for ax,i in zip(axs[row],ix):
  f=next(x for x in data[id] if x['f']==i);cam=f['cams'][f['best']];x,y=cam['xy'];ax.imshow(Image.open(cam['src']));ax.set_xlim(x-300,x+300);ax.set_ylim(y+120,y-120);ax.axis('off');ax.set_title(id+' F'+str(i),fontsize=8)
fig.tight_layout();fig.savefig('cache/inspect.png',dpi=85)
