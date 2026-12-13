import json
from pathlib import Path
s = json.loads(Path('demo.json').read_text())
assert len(s)==36
Path('Demo.html').write_text(Path('viewer.html').read_text().replace('DATAHERE',json.dumps(s,separators=(',',':'),ensure_ascii=False,allow_nan=False)))
