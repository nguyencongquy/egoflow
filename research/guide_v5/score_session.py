"""Retrospective scorer only. Never loaded by the running Studio."""
from pathlib import Path
import sys
exec(open('audit.py').read().split('track = []')[0])
root=Path(sys.argv[1])
events=[json.loads(s) for s in (root/'events.jsonl').read_text().splitlines()]
sessions={};rows=[]
for e in events:
 token=e['scene'];k=token[-2:]
 if e['event']=='start':sessions[token]=[e];continue
 if token not in sessions:continue
 sessions[token].append(e)
 if e['event']!='finish':continue
 group=sessions.pop(token)
 c=next(x for x in roster if x['id']==k)
 sc=ds[c['scene']];cat=c['cat']
 doc=load(root/e['snapshot'])
 G={int(i):field(g) for i,g in labels[k].items()}
 P={i:cloud(i,g) for i,g in G.items()}
 seen=ok=good=bad=extra=outside=anchors=auto=auto_ok=0
 ids=set()
 for f in doc['frames']:
  i=f['frame_index']
  if i<c['a'] or i>c['b']:continue
  if i not in G:
   extra+=len(f['boxes']);continue
  if len(f['boxes'])!=1:
   bad+=1;continue
  b=f['boxes'][0]
  ids.add(b['track_id']);seen+=1;anchors+=b['source']=='keyframe'
  u=evaluate(i,field(b))[0]
  ok+=u;good+=int(u and b['nuscenes_category']==cat and b['visibility']==labels[k][str(i)]['visibility'])
  if b['source']=='interpolated':auto+=1;auto_ok+=u
 if k=='05':
  outside=sum(any(x['start_frame']<=i<=x['end_frame'] and x['reason']=='outside' and x['track_id'] in ids for x in doc['absence_intervals']) for i in [4,5])
 rows.append(dict(scene=token,kind=e['kind'],file=e['snapshot'],seconds=round(e['time']-group[0]['time'],2),required=len(G),seen=seen,geometry=ok,with_visibility=good,auto=auto,auto_pass=auto_ok,anchors=anchors,extra=extra,outside=outside,ids=len(ids),screen=int(good==len(G) and not extra and len(ids)==1 and (k!='05' or outside==2)),**{n:sum(x['event']==n for x in group) for n in ['save','edit','fit','guide','undo']}))
if rows:save(str(root/'scores'),rows)
print(len(rows),'recorded',len(sessions),'unfinished')
