import hashlib,json,subprocess,sys
from pathlib import Path
a={}
for d in [Path('../../EgoFlow-CVAT-P0-Recovery/source'),Path('../guide_v5'),Path('../guide_v6')]:
 a[str(d)]={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in d.rglob('*') if not p.is_symlink() and p.is_file() and not any(x.startswith('pilot-') for x in p.parts) and p.suffix not in ('.pyc','.db','.sqlite3','.log','.err') }
 print(d,len(a[str(d)]))
a['listener']=subprocess.check_output(['lsof','-nP','-iTCP:58942','-iTCP:56504','-iTCP:57218','-sTCP:LISTEN'],text=True)
print(a['listener'])
if sys.argv[1]=='before':Path('immutable.json').write_text(json.dumps(a))
else:assert a==json.loads(Path('immutable.json').read_text())
