import json,numpy as np
D=json.load(open('runs.json'))
def stat(rows):
 a=[d for d in rows if d['strict']!=None]
 if not a:return '-'
 return ' '.join(map(str,[len(a),*[sum(d[z] for d in a) for z in ['strict','tight','pass_both']],*[round(float(np.mean([d[z] for d in a])),3) for z in ['iou','recall','purity','xyz','yaw']],sum(d['shared']==0 for d in a),sum(d['neighbors']>0 for d in a)]))
for task in ['I','Hold','CV','Studio']:
 r=[d for d in D if d['task']==task];print(task,stat(r))
 for k in sorted(set(x['case'] for x in r)):
  a=[x for x in r if x['case']==k];print(k,stat(a),' '.join(str(x['frame']) for x in a if x['pass_both'] and task!='Studio'))
 if task!='I':
  for i in [1,2,3,4,8,10,16]:print('+',i,stat([x for x in r if x['step']==i]))
for g in range(2,17):
 a=[d for d in D if d['task'] in ['I','Gap'] and d['right']-d['left']==g];by={}
 for d in a:by.setdefault((d['case'],d['left'],d['right']),[]).append(d['pass_both'])
 print(g,len(by),sum(None not in q for q in by.values()),sum(all(q) for q in by.values()),[k for k,v in by.items() if all(v)][:4])
