exec(open('inputs.py').read())
import pandas as pd,json
dest=Path('../V11')
lookup={c['id']:c for c in cases}
old={(o['case'],o['i']):field(o) for o in load('../V10/reviewed_copy.json')}
pool=load(dest/'boxes.json')
shapes=np.load(dest/'shapes.npz')
rows=[]
for e in pd.read_csv(dest/'before_after.csv').itertuples():
 if not e.group89 and not e.proposed:continue
 status='win' if e.after>e.before else 'fail' if e.proposed else 'miss' if e.possible else 'none'
 c=lookup[e.case];sc=ds[c['scene']];x=old[e.case,e.i];y=tup(pool[int(e.best)])
 vox=shapes[e.case]
 g=proxy(raw(e.i)[0],sc['truth'][c['track']][e.i][0])
 def hull(b):
  return local(np.array(b[0])+np.einsum('ij,kj->ki',rot(b[2]),np.array([[x,y,z] for x in [-1,1] for y in [-1,1] for z in [-1,1]])*half(b)),y).round(4).tolist()
 h=np.max(abs(np.array([hull(z) for z in [x,y,g]])),axis=(0,1))
 p=local(raw(e.i)[0],y);p=p[(abs(p)<=h+[1.5,1.3,1.1]).all(1)]
 rows.append(dict(name=f'{e.case} · F{e.i}',scene=c['scene'],shape=vox.round(3).tolist(),tag='Đề xuất' if e.proposed else 'Chỉ xem',status=status,risk=e.score,xyz=p.round(3).tolist(),h=h.tolist(),old=hull(x),new=hull(y),ref=hull(g),b=[e.old_center,e.old_yaw,e.old_iou],a=[e.new_center,e.new_yaw,e.new_iou]))
s="""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>EgoFlow · V11</title><style>body{background:#0b1826;color:#e0edf7;max-width:1150px;margin:3vw auto;padding:0 2vw;font:16px system-ui}select,button{background:#203a51;color:white;border:0;padding:10px;border-radius:7px;font:inherit}canvas{width:100%;background:#102237;border-radius:12px}p{line-height:1.6}small{color:#aac4d7}label{padding-right:12px}b{color:#64e4cb}</style>
<small>EGOFLOW　/　V11　/　QC NGOẠI TUYẾN</small><h1>V11 · Lỗi bám xe qua 16 bước</h1>
<p>Xanh là ứng viên trước QC. Cam là hộp V10. Chỉ nhóm đầu được giữ thay đổi trong bản sao.</p>
<select id="group"></select> <button id="prev">←</button> <select id="sel"></select> <button id="next">→</button>　<label style="color:#ffb952"><input id="old" type="checkbox" checked>V10 QC</label><label style="color:#64e4cb"><input id="new" type="checkbox" checked>Ứng viên đầu</label><label style="color:#cd99ff"><input id="ref" type="checkbox">Tham chiếu</label>
<p id="note"></p><canvas id="plot" width="1600" height="780"></canvas>
<p>Hình dạng tích lũy theo trục xe · Trên và bên · Ô 15 cm · Màu sáng hơn khi nhiều khung cùng quan sát. Dùng để tìm vùng xe, không dùng trực tiếp làm nhãn.</p><canvas id="shape" width="1600" height="400"></canvas><p>Điểm xám từ scan hiện tại. Trục xoay theo ứng viên đầu. Cùng tỷ lệ ngang dọc trong từng hình. Điểm xếp hạng chỉ dùng để xếp hàng, chưa hiệu chuẩn thành xác suất. Hộp tham chiếu tự động có thể lẫn điểm nền hoặc xe bên cạnh.</p><script>const all="""+json.dumps(rows)+""";const $=s=>document.getElementById(s),sel=$('sel'),ctx=$('plot').getContext('2d');let rows=[];
function filter(){rows=all.filter(v=>v.status===$('group').value);sel.innerHTML='';rows.forEach((v,i)=>sel.add(new Option(v.name,i)));draw()}
function draw(){let v=rows[sel.selectedIndex],h=v.h,fmt=x=>x.toFixed(3),val=i=>fmt(v.b[i])+' → '+fmt(v.a[i]);
$('note').textContent=v.scene+' · '+v.tag+' · xếp hạng '+fmt(v.risk)+' · Tâm (m) '+val(0)+' · Yaw (°) '+val(1)+' · IoU '+val(2);
let c=$('shape').getContext('2d');c.clearRect(0,0,1600,400);let w=370/Math.max(3,...v.shape.map(p=>Math.abs(p[0])));for(let [x,y,z,n] of v.shape){c.fillStyle=n>2?'#72ecd2':n>1?'#5b91b0':'#344f67';c.fillRect(400+x*w,200-y*w,5,5);c.fillRect(1200+x*w,200-z*w,5,5)}ctx.clearRect(0,0,1600,780);for(let [x,y,w,H,a,b,label] of [[0,0,930,780,0,1,'Trên'],[930,0,670,390,0,2,'Bên'],[930,390,670,390,1,2,'Trước / sau']]){
ctx.save();ctx.beginPath();ctx.rect(x,y,w,H);ctx.clip();ctx.fillStyle='#acc7d9';ctx.font='23px system-ui';ctx.fillText(label,x+20,y+33);ctx.translate(x+w/2,y+H/2+15);
let scale=Math.min((w-40)/(h[a]*2+1.5),(H-70)/(h[b]*2+1));
for(const p of v.xyz){ctx.fillStyle='#b4cddd';ctx.fillRect(scale*p[a]-1.8,-scale*p[b]-1.8,3.6,3.6)}
for(const [k,color,dash] of [['old','#ffb952',[]],['new','#64e4cb',[12,5]],['ref','#cd99ff',[4,6]]]){
if(!$(k).checked)continue;ctx.lineWidth=2.7;ctx.strokeStyle=color;ctx.setLineDash(dash);ctx.beginPath();v[k].forEach((p,i)=>{for(let j of [1,2,4])if(i<(i^j)){let q=v[k][i^j];ctx.moveTo(scale*p[a],-scale*p[b]);ctx.lineTo(scale*q[a],-scale*q[b])}});ctx.stroke()}ctx.restore()}}
function step(n){sel.selectedIndex=(sel.selectedIndex+n+rows.length)%rows.length;draw()}
$('prev').onclick=()=>step(-1);$('next').onclick=()=>step(1);$('group').onchange=filter;for(let k of ['ref','new','old','sel'])$(k).onchange=draw;filter()</script></html>"""
opts=''
for key,label in [('win','Sửa đạt'),('fail','Đề xuất còn sai'),('miss','Có ứng viên đạt · Không đề xuất'),('none','Chưa có ứng viên đạt')]:
 n=sum(r['status']==key for r in rows)
 if n:opts+=f'<option value="{key}">{label} ({n})</option>'
s=s.replace('<select id="group">','<select id="group">'+opts)
(dest/'REVIEW.html').write_text(s)
