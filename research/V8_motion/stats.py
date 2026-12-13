import pandas as pd
f=pd.read_csv('frames.csv')
m=f[f.vehicle & f.moving]
for name,g in [('all',f),('moving',m),('brake',m[m.brake]),('turn',m[m.turn]),('both',m[m.turn&m.brake])]:
 v=g[g.valid==1]
 print(name,g.case.nunique(),len(v),v[['base','free','first','safe','bank','new','safe_strict']].sum().tolist(), 'lost free/safe',sum(g.free<g.base),sum(g.safe<g.base),'whole',g.groupby('case')[['base','safe','bank']].min().sum().tolist(),'unscored adds',sum(g[g.valid==0].new))
t=m.groupby('case').agg({'scene':'first','span':'first','heading':'first','drop':'first','valid':'sum','emit':'sum','agree':'sum','base':'sum','free':'sum','new':'sum','safe':'sum','bank':'sum'})
print(t.round(1).to_string());t.to_csv('segments.csv')
print('new flags',sum(f.other>0),sum(f.other>f.npoints/2))
