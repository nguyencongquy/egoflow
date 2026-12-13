from pathlib import Path
s=Path('../guide_v3/verified/run.py').read_text().replace('../../yaw_qc','../yaw_qc')
s=s.replace('x, why = refine(b, cloud(i, b), cat)','x, why = between(b,cloud(i,b),cat,inputs[l,mode],inputs[r,mode])')
s=s.replace('dump("cases.json", cases)','assert cases==load("../guide_v3/verified/cases.json")\ndump("cases.json", cases)')
s=s.replace('    @lru_cache(None)','''    @lru_cache(None)''')
s=s.replace('if not dev and mode == "clean":','if not dev and mode == "clean":')
s=s.replace('            for name, j in options.items():','''            options["oldgap"]=oldgap[k,l,mode]
            for name, j in options.items():''')
s=s.replace('ds = mini()', '''ds = mini()
oldgap={(x['case'],int(x['l']),x['mode']):int(x['r']) for x in csv.DictReader(open('../guide_v3/verified/decisions.csv'))}''')
s=s.replace('    for l in ([a, 8]', '''    for l in ([a, 8]''')
s=s.replace('            if G[l]:','''            if mode=='cleanFit' and inputs.get((l,'clean'))==inputs.get((l,'cleanFit')) and all(inputs.get((i,'clean'))==inputs.get((i,'cleanFit')) for i in G):
                pass
            if G[l]:''')
s=s.replace('            if dev:', '            if dev:')
Path('run.py').write_text(s)
