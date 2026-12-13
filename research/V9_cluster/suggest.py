"""Exploratory proposal list. Never write cuboids to Studio."""
from pathlib import Path
import pandas as pd
d=Path('../V9_cluster')
k=['case','i']
old=pd.read_csv('../V8_quality/target.csv',usecols=k+['quality']).rename(columns={'quality':'old_score'})
s=pd.read_csv(d/'blind.csv').sort_values('quality',ascending=False).drop_duplicates(k).merge(old,on=k)
s=s[(s.old_score<=.15)&(s.quality-s.old_score>=.20)&(s.x_ground==0)&(s.rotate<5)&(s['shift']<1.5)]
s[k+['j','tag','old_score','quality']].to_csv(d/'suggestions.csv',index=False)
# Retrospective scoring only
m=s.merge(pd.read_csv(d/'scored.csv')[k+['j','ok']],on=k+['j']).merge(pd.read_csv(d/'ab.csv'),on=k)
print(m.groupby('decision').ok.agg(['sum','size']))
print('harm',sum(m.before>m.ok))
