import pandas as pd
u=pd.read_csv('second.csv')
assert (u.after>=u.base).all() and (u.added*u.emit).sum()==0
m=u[u.moving&u.vehicle]
print(m.groupby('case')[['base','safe','beststrip','single','both','after','added','other_count']].sum().to_string())
for name,d in [('all',u),('moving',m),('brake',m[m.brake]),('turn',m[m.turn]),('both',m[m.brake&m.turn])]:
 print(name,len(d),int(d.valid.sum()),d[['base','safe','after','added','strict']].sum().tolist(),'unscored',sum((d.valid==0)&(d.added==1)),'whole',d.groupby('case').after.min().sum())
print(u[u.added==1][['case','i','valid','after','strict','other_count','count']].to_string(index=False))
