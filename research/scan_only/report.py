from raw import *
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
d=load('plot.json')
for k,rows in d.items():
 docs=load('exports/qc-'+k+'.json')
 for a in rows:
  i=a['row']['frame'];fr=docs['frames'][i];assert fr['frame_index']==i
  if not a['fit']:assert not fr['boxes'];continue
  b=fr['boxes'][0];p,h,g=get(k,i)
  q=mul(p,rot(g[2]).T)+g[0]-b['center_xyz']
  q=mul(q,rot(b['rotation_wxyz']));e=np.array(b['size_wlh'])[[1,0,2]]/2
  inside=q[(abs(q)<=e).all(1)]
  assert len(inside)==a['row']['points']+a['row']['extra_inside']
  assert max(np.r_[e-inside.max(0),e+inside.min(0)])<.00301
fig,axs=plt.subplots(2,1,figsize=(10,6.7),facecolor='#0e1e2e')
a=d['03'][7];points=np.array(a['p'])
for j,ax in enumerate(axs,1):
 ax.set_facecolor('#0e1e2e')
 for v,col in [(0,'#587590'),(1,'#f6faff')]:
  p=points[points[:,3]==v];ax.scatter(p[:,0],p[:,j],s=6,color=col)
 for name,col,ls in [('old','#ffac60','--'),('fit','#50ebbf','-')]:
  lo,hi=np.array(a[name]);l=hi-lo
  ax.add_patch(Rectangle((lo[0],lo[j]),l[0],l[j],fill=False,lw=1.6,ls=ls,edgecolor=col))
 ax.set_xlim(-3,3);ax.set_ylim(-1.22,1.22);ax.set_aspect('equal');ax.set_title(['Trên','Bên'][j-1],loc='left',color='white');ax.tick_params(colors='#adc4d8')
 for sp in ax.spines.values():sp.set_visible(False)
fig.suptitle('03  /  F17     •     Cam: hộp cũ 5,03 m      /      Xanh: cụm LiDAR 4,224 m',color='white',fontsize=15)
plt.tight_layout();fig.savefig('F17.png',dpi=114)
print('76 fits verified')
