from pathlib import Path
dest=Path('../V9_cluster')
v=Path('../V8_quality')
s=(v/'offline.py').read_text()
s=s[:s.index("dest=Path")]+"""dest=Path('../V9_cluster')
v=Path('../V8_quality')
target=pd.read_csv(v/'qc188.csv').rename(columns={'after_ok':'ok'})
pool=pd.read_csv(dest/'scored.csv')
lookup={c['id']:c for c in cases}
base={(o['case'],o['i']):field(o) for o in load(v/'offline_long.json')}
boxes={(k,'L',i,'-'.join(map(str,spec))):tup(x) for k,i,h in load(dest/'bank.json') for spec,x in h}
"""+s[s.index('def digest'):]
s=s.replace('if not e.ok:',"""if e.decision=='review_ground_or_neighbor':reason='held_v8'
 if e.decision=='no_passing_candidate':""").replace("&(pool.task=='L')","").replace('risk=1-e.quality','risk=e.risk')
(dest/'offline.py').write_text(s)
s=(v/'validate.py').read_text().replace("dest=Path('../V8_quality')","dest=Path('../V9_cluster')")
s=s[:s.index('source=')]+"""source={(o['case'],o['i']):field(o) for o in load('../V8_quality/offline_long.json')}
edits={(o['case'],o['i']) for o in load('../V8_quality/patch.json')}
"""+s[s.index('copy='):]
s=s.replace('assert len(diff)==12',"""assert diff=={(o['case'],o['i']) for o in load(dest/'patch.json')}
assert not diff&edits""").replace('i=e.i;ok=', 'i=e.i;before=int(e.B_pass or (k,i) in edits);ok=').replace('ok>=e.B_pass','ok>=before').replace('if e.B_pass:', 'if before:').replace('before=e.B_pass','before=before')
(dest/'validate.py').write_text(s)
