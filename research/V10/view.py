exec(open('inputs.py').read())
import pandas as pd,json
dest=Path('../V10')
lookup={c['id']:c for c in cases}
def boxes(path):return {(o['case'],o['i']):field(o) for o in load(path)}
old=boxes('../V9_cluster/offline_long.json')
pool=load(dest/'boxes.json')
f=pd.read_csv(dest/'benchmark.csv').merge(pd.read_csv(dest/'full.csv')[['case','i','proposal']],on=['case','i'])
rows=[]
for e in f.itertuples():
 target=e.decision=='no_passing_candidate'
 if not target and pd.isna(e.proposal):continue
 status=('win' if e.ok_new else 'miss' if e.possible else 'none') if target else ('locked' if e.ok else 'other' if e.ok_new else 'fail')
 c=lookup[e.case];sc=ds[c['scene']];x=old[e.case,e.i];y=tup(pool[e.best])
 g=proxy(raw(e.i)[0],sc['truth'][c['track']][e.i][0])
 def hull(b):
  return local(np.array(b[0])+np.einsum('ij,kj->ki',rot(b[2]),np.array([[x,y,z] for x in [-1,1] for y in [-1,1] for z in [-1,1]])*half(b)),y).round(4).tolist()
 h=np.max(abs(np.array([hull(z) for z in [x,y,g]])),axis=(0,1))
 p=local(raw(e.i)[0],y);p=p[(abs(p)<=h+[1.5,1.3,1.1]).all(1)]
 rows.append(dict(name=f'{e.case} · F{e.i}',scene=c['scene'],tag='Chỉ xem' if pd.isna(e.proposal) else e.proposal,status=status,risk=e.score,xyz=p.round(3).tolist(),h=h.tolist(),old=hull(x),new=hull(y),ref=hull(g),b=[e.err,e.angle,e.iou],a=[e.err_new,e.angle_new,e.iou_new]))
s="""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>EgoFlow · V10</title><style>body{background:#0b1826;color:#e0edf7;max-width:1150px;margin:3vw auto;padding:0 2vw;font:16px system-ui}select,button{background:#203a51;color:white;border:0;padding:10px;border-radius:7px;font:inherit}canvas{width:100%;background:#102237;border-radius:12px}p{line-height:1.6}small{color:#aac4d7}label{padding-right:12px}b{color:#64e4cb}</style>
<small>EGOFLOW　/　V10　/　QC NGOẠI TUYẾN</small><h1>V10 · Lỗi bám xe qua 16 bước</h1>
<p>Ba nhóm đầu gồm 89 lỗi. Xanh là ứng viên đứng đầu trước lọc. Chỉ xem nghĩa là không qua cổng đề xuất. Hộp đúng được giữ nguyên trong bản sao QC.</p>
<select id="group"></select> <button id="prev">←</button> <select id="sel"></select> <button id="next">→</button>　<label style="color:#ffb952"><input id="old" type="checkbox" checked>V9 QC</label><label style="color:#64e4cb"><input id="new" type="checkbox" checked>Ứng viên đầu</label><label style="color:#cd99ff"><input id="ref" type="checkbox">Tham chiếu</label>
<p id="note"></p><canvas id="plot" width="1600" height="780"></canvas>
<p>Điểm xám từ scan hiện tại. Trục xoay theo ứng viên đầu. Cùng tỷ lệ ngang dọc trong từng hình. Điểm xếp hạng chỉ dùng để xếp hàng, chưa hiệu chuẩn thành xác suất. Hộp tham chiếu tự động có thể lẫn điểm nền hoặc xe bên cạnh.</p><script>const all="""+json.dumps(rows)+""";const $=s=>document.getElementById(s),sel=$('sel'),ctx=$('plot').getContext('2d');let rows=[];
function filter(){rows=all.filter(v=>v.status===$('group').value);sel.innerHTML='';rows.forEach((v,i)=>sel.add(new Option(v.name,i)));draw()}
function draw(){let v=rows[sel.selectedIndex],h=v.h,fmt=x=>x.toFixed(3),val=i=>fmt(v.b[i])+' → '+fmt(v.a[i]);
$('note').textContent=v.scene+' · '+v.tag+' · xếp hạng '+fmt(v.risk)+' · Tâm (m) '+val(0)+' · Yaw (°) '+val(1)+' · IoU '+val(2);
ctx.clearRect(0,0,1600,780);for(let [x,y,w,H,a,b,label] of [[0,0,930,780,0,1,'Trên'],[930,0,670,390,0,2,'Bên'],[930,390,670,390,1,2,'Trước / sau']]){
ctx.save();ctx.beginPath();ctx.rect(x,y,w,H);ctx.clip();ctx.fillStyle='#acc7d9';ctx.font='23px system-ui';ctx.fillText(label,x+20,y+33);ctx.translate(x+w/2,y+H/2+15);
let scale=Math.min((w-40)/(h[a]*2+1.5),(H-70)/(h[b]*2+1));
for(const p of v.xyz){ctx.fillStyle='#b4cddd';ctx.fillRect(scale*p[a]-1.8,-scale*p[b]-1.8,3.6,3.6)}
for(const [k,color,dash] of [['old','#ffb952',[]],['new','#64e4cb',[12,5]],['ref','#cd99ff',[4,6]]]){
if(!$(k).checked)continue;ctx.lineWidth=2.7;ctx.strokeStyle=color;ctx.setLineDash(dash);ctx.beginPath();v[k].forEach((p,i)=>{for(let j of [1,2,4])if(i<(i^j)){let q=v[k][i^j];ctx.moveTo(scale*p[a],-scale*p[b]);ctx.lineTo(scale*q[a],-scale*q[b])}});ctx.stroke()}ctx.restore()}}
function step(n){sel.selectedIndex=(sel.selectedIndex+n+rows.length)%rows.length;draw()}
$('prev').onclick=()=>step(-1);$('next').onclick=()=>step(1);$('group').onchange=filter;for(let k of ['ref','new','old','sel'])$(k).onchange=draw;filter()</script></html>"""
opts=''
for key,label in [('win','89 · Đứng đầu đạt'),('miss','89 · Chọn nhầm'),('none','89 · Thiếu ứng viên đạt'),('locked','Ngoài 89 · Khóa hộp đúng'),('other','Ngoài 89 · Cứu được'),('fail','Ngoài 89 · Còn sai')]:
 n=sum(r['status']==key for r in rows)
 if n:opts+=f'<option value="{key}">{label} ({n})</option>'
s=s.replace('<select id="group">','<select id="group">'+opts)
(dest/'REVIEW.html').write_text(s)
