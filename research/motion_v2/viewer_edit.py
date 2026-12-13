from pathlib import Path
s=Path('../bench_yaw/render.py').read_text().replace('for d in D:',"""from paired import base,key
for d in D:
 old=base[key(d)]
 d['old']={k:old[k] for k in ('pass_both','xyz','yaw','recall','iou','mode')}
""").replace(" d['ext']=", """ before=old['box']
 t=mul(np.array(list(itertools.product([-1,1],repeat=3)))*half(before),rot(before[2]).T)+before[0]
 d['old']['corners']=mul(t-x['center'],rot(x['axis'])).round(5).tolist()
 d['ext']=""")
Path('render.py').write_text(s)
s=Path('../bench_yaw/template.html').read_text().replace('Hộp tự sinh bám được bao nhiêu điểm?','Trước và sau · Tâm hộp và góc xoay').replace('Nội suy đầu–cuối','Nội suy + scan').replace('Thử khoảng ngắn hơn','Khoảng ngắn + scan').replace('Đuôi tự động Studio','Đuôi Studio → dự báo giảm dần').replace('Vận tốc đều từ hai mốc','CV → dự báo giảm dần').replace('</select><select id=g>', '''<option value=History>Dự báo từ scan quá khứ</option><option value=TStudio>Đuôi Studio + scan đích</option><option value=TCV>Hai mốc đầu + scan đích</option><option value=THold>Một mốc + scan đích</option></select><select id=g>''').replace('Cam · Hộp tự sinh','Cam · Sau').replace('<div id=bar>', '''<label style="color:#a3b5fc"><input type=checkbox checked id=compare onchange="draw(idx)">Tím nét đứt · Trước</label><div id=bar>''').replace("jump('08','Gap','20–27')","jump('08','I','13–29')").replace('08 · Nội suy 6/6','08 · Nội suy dài').replace('08 · Dự báo 4/4','08 · Dự báo').replace("jump('02','I','20–23')\n","jump('03','I','10–19')\n")
s=s.replace("document.querySelectorAll('canvas').forEach", """if(d.strict!=null)$('details').innerHTML+='<p style="color:#b7baff">Trước · '+d.old.mode+' · '+(d.old.pass_both?'đạt':'trượt')+'<br>Tâm '+f(d.old.xyz)+' m · Yaw '+d.old.yaw.toFixed(2)+'° · IoU '+f(d.old.iou)+' · Giữ '+pct(d.old.recall)+'</p>'
document.querySelectorAll('canvas').forEach""").replace("let a=Math.min(...p.map","let pp=p;if($('compare').checked)p=p.concat(d.old.corners);let a=Math.min(...p.map").replace("c.strokeStyle='#ffb555'","""p=pp;if($('compare').checked){c.setLineDash([10,7]);c.strokeStyle='#a3b5fc';c.beginPath();d.old.corners.forEach((z,j)=>{for(let k of [1,2,4])if(!(j&k)){c.moveTo(X(z[u]),Y(z[v]));c.lineTo(X(d.old.corners[j|k][u]),Y(d.old.corners[j|k][v]))}});c.stroke();c.setLineDash([])}
c.strokeStyle='#ffb555'""")
Path('template.html').write_text(s)
