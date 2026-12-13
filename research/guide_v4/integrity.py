from pathlib import Path
import hashlib,subprocess,json,sys
d=Path('../../EgoFlow-CVAT-P0-Recovery/source')
sig={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in d.rglob('*') if f.is_file() and not f.is_symlink() and f.suffix not in ('.pyc','.db','.sqlite3')}
sig['listener']=subprocess.check_output(['lsof','-nP','-iTCP:58942','-sTCP:LISTEN'],text=True)
print(len(sig)-1,sig['listener'])
if sys.argv[1]=='before':Path('studio.json').write_text(json.dumps(sig))
else:assert sig==json.loads(Path('studio.json').read_text())
