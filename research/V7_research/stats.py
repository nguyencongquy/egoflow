import pandas as pd
def read(p):return pd.read_csv(p+'.csv',dtype={'case':str})
f=read('paired')
flags=read('flags').pivot(index=['case','task','i'],columns='arm',values=['road','neighbor'])
flags.columns=[''.join(x) for x in flags.columns]
f=f.join(flags,on=['case','task','i'])
for t in ['I','L','T']:
 g=f[(f.task==t)&(f.valid==1)]
 print(t,'valid/gain/lost',len(g),sum(g.B_pass>g.A_pass),sum(g.B_pass<g.A_pass))
 m=g[g.roadA.notna()&g.roadB.notna()]
 print('road paired',len(m),m.roadA.sum(),m.roadB.sum(),'new flags',sum(m.roadB>m.roadA),'lost with new flag',sum((m.roadB>m.roadA)&(m.A_pass>m.B_pass)))
 print('gain previously blank',sum((g.B_pass>g.A_pass)&(g.A_emitted==0)))
 print('affected objects better/equal/worse',g.eval('B_pass-A_pass').groupby(g.case).sum().apply(lambda x:(x>0)-(x<0)).value_counts().to_dict())
d=read('../V7_research/diagnostics')
for t,g in d[d.valid==1].groupby('task'):
 b=g[g.base==0]
 print(t,len(b),'miss',sum(b.emit==0),'rescue',b[['center','yaw','size','pose','z']].sum().to_dict(),'check', (b[['coverage','purity','tight']]==0).sum().to_dict())
 print('by log',g.log.nunique())
m=d[d.midpass.notna()]
g=m.groupby('case')
print('mid pairs',len(g),m.valid.sum(),m.base.sum(),m.midpass.sum(),m[m.anchor==0].midpass.sum(),m[m.anchor==0].base.sum(),g.base.min().sum(),g.midpass.min().sum(),sum(m.midpass<m.base))
print((g.midpass.sum()-g.base.sum()).value_counts().sort_index())
print('strict failures',d[(d.task=='L')&(d.valid==1)&(d.strict==1)&(d.base==0)].shape)
