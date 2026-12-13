from lab import *
rows={(r['case'],int(r['frame'])):r for r in csv.DictReader(open('quality.csv'))}
labels=load('labels.json');data={}
for id,i,g,p,f,sc,c in frames():
 r=rows[id,i];boxes={'ref':g};b=labels[id].get(str(i))
 if b:boxes['fit']=[b[k] for k in ('center_xyz','size_wlh','rotation_wxyz')]
 h=half(g);p=p[(abs(p)<h+[1.2,1.2,.65]).all(1)]
 if b:
  u=boxes['fit'];sel=(abs(loc(mul(p,rot(g[2]).T)+g[0],u))<=half(u)).all(1)
  assert int(sel.sum())==int(r['raw_new'])
 else:sel=np.zeros(len(p),bool)
 cm={}
 for n,cf in f['cameras'].items():
  cm[n]=dict(url='../../../work/nuscenes-mini-rgb/'+cf['filename'],dt=round((cf['timestamp_us']-sc['frames'][i]['lidar_ts'])/1000),lines={k:proj(corners(v),cf) for k,v in boxes.items()})
 data.setdefault(id,[]).append(dict(r=r,p=np.c_[p,sel].round(4).tolist(),size=h.tolist(),cams=cm,best=cams(g,f)[0][1],lines={k:loc(corners(v),g).round(4).tolist() for k,v in boxes.items()}))
Path('QC.html').write_text(Path('qc.tpl').read_text().replace('DATA_HERE',json.dumps(data,separators=(',',':'))))
