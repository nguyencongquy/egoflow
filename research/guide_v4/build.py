import json
from pathlib import Path
s=[]
for tag,folder in [('B','.'),('A','../guide_v3/verified')]:
 for d in json.loads(Path(folder,'demo.json').read_text()):
  d['version']=tag;s.append(d)
assert len(s)==72
Path('Demo.html').write_text(Path('viewer.html').read_text().replace('DATAHERE',json.dumps(s,separators=(',',':'),ensure_ascii=False,allow_nan=False)))
