from pathlib import Path
import hashlib,subprocess,sys,shutil,json
def cmd(*args):return subprocess.check_output(args,text=True).strip()
root=Path('../EgoFlow-CVAT-P0-Recovery/source').resolve()
pid=cmd('lsof','-nP','-tiTCP:58942','-sTCP:LISTEN')
cwd=cmd('lsof','-a','-p',pid,'-d','cwd','-Fn').split('\nn')[-1]
assert cwd==str(root)
d=dict(pid=pid,cwd=cwd,start=cmd('ps','-p',pid,'-o','lstart='),listener=cmd('lsof','-nP','-iTCP:58942','-sTCP:LISTEN').splitlines()[-1].split('TCP ')[-1],files={})
for p in sorted(root.rglob('*')):
 if p.is_symlink() or not p.is_file() or p.suffix in ['.db','.sqlite','.sqlite3'] or p.name.startswith('.env'):continue
 d['files'][str(p.relative_to(root))]=hashlib.sha256(p.read_bytes()).hexdigest()
m=Path('manifests')
if sys.argv[1]=='before':
 for arm in 'AB':
  shutil.copytree(root,arm,ignore=shutil.ignore_patterns('node_modules','.env*','*.db*','*.sqlite*','__pycache__'))
  assert not any(p.is_symlink() for p in Path(arm).rglob('*'))
  assert all(hashlib.sha256((Path(arm)/k).read_bytes()).hexdigest()==v for k,v in d['files'].items() if 'node_modules/' not in k)
(m/(sys.argv[1]+'.json')).write_text(json.dumps(d,indent=1))
print(len(d['files']),d==json.loads((m/'before.json').read_text()))
