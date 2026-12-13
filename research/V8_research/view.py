import pandas as pd
from pathlib import Path
d=pd.read_csv('frames.csv').merge(pd.read_csv('probe.csv'),on=['case','i','valid'])
s=pd.read_csv('segments.csv').sort_values(['ok','case'],ascending=[False,True])
html="""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>EgoFlow • 71 đoạn</title>
<style>body{font:15px system-ui;margin:3vw;background:#0b1723;color:#e0ecf6}h1{font-size:30px}small,span{color:#a6bfd4}button,select{background:#20344a;color:white;border:0;border-radius:4px;padding:8px;font:inherit;cursor:pointer}td button{width:100%;font-size:12px;padding:8px 2px}td,th{padding:2px}th{position:sticky;top:0;background:#0b1723;font-size:13px}button:focus,button:hover{outline:2px solid white}table{width:100%;min-width:830px;text-align:center}#box{overflow:auto;max-height:59vh}.p{background:#096554}.G{background:#963742}.F{background:#885017}.N{background:#514882}.M{background:#344153}#info{padding:14px;background:#152a3d;line-height:1.7;margin:14px 0;min-height:55px}b{color:#6be2c0}p{line-height:1.55}</style>
<small>EGOFLOW　/　V7　/　ĐỐI CHIẾU 16 BƯỚC</small><h1>Vì sao chỉ một đoạn đạt cả 15 khung?</h1>
<p><b>357 đạt</b>　·　G 382 sai hình học　·　F 183 chưa sát điểm　·　N 113 thiếu hộp　·　? 30 thiếu tham chiếu<br>Đầu và cuối là hai mốc. Chọn ô để xem số đo tại frame thật. Dấu * chỉ nguy cơ bám nhầm theo điểm, chưa xác minh ID.</p>
<select id="filter"><option value="">Tất cả 71 đoạn</option><option value="static">Dịch tối đa 0,5 m</option><option value="moving">Dịch trên 0,5 m</option><option value="risk">Nguy cơ nhầm ID</option><option value="full">Đủ tham chiếu</option></select> <span id="count"></span>
<div id="info">Chọn khung để xem chi tiết</div><div id="box"><table><thead><tr><th>ID</th><th>Loại</th><th>Mốc</th><th>Đạt</th>""" + ''.join('<th>+%s</th>'%i for i in range(1,16))+'</tr></thead><tbody id="rows"></tbody></table></div>'
html+="""<p><small>Độ dịch tính từ tâm nhãn vật lý đầu đến vị trí xa nhất trong đoạn. Tham chiếu chấm fit lấy biên điểm trong hộp nuScenes, chưa kiểm tay. Kết quả không đại diện cho thời gian tiết kiệm.</small></p>
<script>const tracks="""+s.to_json(orient='records')+',frames='+d.to_json(orient='records')+""";
let el=id=>document.getElementById(id),fmt=(x,n=2)=>x==null||x===999?'—':x.toFixed(n);
function show(t,f){el('info').innerHTML='<b>'+t.case+' · '+t.scene+' · F'+f.i+'</b>　'+t.cat+'　·　'+fmt(t.distance)+' m dịch tối đa　·　'+fmt(f.points,0)+' điểm tham chiếu　·　'+(f.valid?(f.union?'Vùng cố định hoặc dự phòng đạt':'Vùng cố định hoặc dự phòng trượt'):'Thiếu tham chiếu')+'<br>Tâm '+fmt(f.center,3)+' m　·　Yaw '+fmt(f.yaw)+'°　·　IoU '+fmt(f.iou,3)+'　·　Hở mặt '+fmt(f.gap,3)+' m　·　Độ phủ '+fmt(f.recall)+'　·　Độ tinh khiết '+fmt(f.purity)}
function render(){let v=el('filter').value,rows=el('rows');rows.innerHTML='';for(let t of tracks){if(v&&!({static:t.distance<=.5,moving:t.distance>.5,risk:t.risk>0,full:t.valid==15}[v]))continue;
let tr=rows.insertRow();for(let x of [t.case,t.cat.split('.')[1],t.l+'–'+t.r,t.ok+'/15'])tr.insertCell().textContent=x;
for(let f of frames.filter(f=>f.case==t.case)){let btn=document.createElement('button');btn.className=!f.valid?'M':!f.emit?'N':!f.strict?'G':!f.ok?'F':'p';btn.textContent=({p:'✓',M:'?',N:'N',G:'G',F:'F'})[btn.className]+(f.id_risk?'*':'');btn.title=t.case+' F'+f.i;btn.onclick=()=>show(t,f);tr.insertCell().append(btn)}}
el('count').textContent=rows.rows.length+' đoạn';rows.querySelector('button.G,button.F,button.N')?.click()}
el('filter').onchange=render;render()</script></html>"""
Path('71_SEGMENTS.html').write_text(html)
