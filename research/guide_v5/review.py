import csv,json
from pathlib import Path
data=list(csv.DictReader(open('qc52.csv')))
assert len(data)==468 and len({(x['case'],x['frame']) for x in data})==468
s="""<!doctype html><html lang="vi"><meta charset=utf-8><title>EgoFlow · 468 khung</title>
<style>body{font:16px system-ui;background:#0e1b28;color:#dbe8fa;margin:3vw}button,select{background:#1a3546;color:#fff;border:1px solid #5e7e94;padding:9px;border-radius:7px}img{width:100%;margin-top:25px}td,th{padding:6px 10px;text-align:left;border-bottom:1px solid #345}span{color:#60e2ca}small{color:#a3bcd3}table{width:100%}</style>
<small>EgoFlow · QC tự động · 52 vật thể · 468 khung</small><h2>Đối chiếu từng scan LiDAR</h2>
<button onclick="step(-1)">←</button> <select></select> <button onclick="step(1)">→</button>　<span></span>
<p>Trên và bên theo hướng tham chiếu. Xanh ngọc là hộp tạm, trắng là điểm trong hộp, cam nghi thuộc nền, đỏ nằm trong hộp lân cận. Phần ngoài ảnh bị cắt. Không suy ra trạng thái che từ số điểm.</p>
<img><table></table>
<script>
const rows=DATA,sel=document.querySelector('select'),map={missing:'thiếu tham chiếu',sparse:'thưa',neighbor:'nghi lẫn vật bên',ground:'nghi lẫn nền',axis_disagrees:'hướng lệch',axis_unverified:'chưa xác minh hướng',screen_only:'chưa có cờ, chưa duyệt tay'};
for(let k of new Set(rows.map(x=>x.case)))sel.add(new Option(k,k));
function step(d){sel.selectedIndex=(sel.selectedIndex+d+52)%52;draw()}
function draw(){let a=rows.filter(x=>x.case===sel.value);document.querySelector('img').src='sheets/'+sel.value+'.png';document.querySelector('span').textContent=a[0].scene+' · '+a[0].category+' · '+a[0].track.slice(0,8);
document.querySelector('table').innerHTML='<tr><th>Khung</th><th>Điểm</th><th>Nền</th><th>Lân cận</th><th>Chênh hướng cạnh</th><th>Kiểm tra</th></tr>'+a.map(x=>'<tr><td>F'+x.frame+'</td><td>'+x.n+'</td><td>'+x.ground+'</td><td>'+x.neighbor+'</td><td>'+(+x.side_delta?Number(x.side_delta).toFixed(1)+'°':'—')+'</td><td>'+x.flags.split('|').map(y=>map[y]).join(' · ')+'</td></tr>').join('')}
sel.onchange=draw;document.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();step(e.key==='ArrowLeft'?-1:1)}};draw()</script></html>"""
Path('QC52.html').write_text(s.replace('DATA',json.dumps(data)))
