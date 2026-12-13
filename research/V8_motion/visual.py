exec(open('inputs.py').read())
import pandas as pd,json
D=Path('../V8_motion')
f=pd.read_csv(D/'audit.csv')
lookup={c['id']:c for c in cases}
rows=[]
for k,i,v in load(D/'second.json'):
 e=f[(f.case==k)&(f.i==i)].iloc[0]
 if not e.moving:continue
 c=lookup[k];sc=ds[c['scene']];cat=c['cat'];b=tup(v)
 g=proxy(raw(i)[0],sc['truth'][c['track']][i][0])
 G={i:g};p=cloud(i,b);P={i:p};ok,s,err,angle,iou=evaluate(i,b)
 q=local(p,b);ids=(abs(q)<half(b)+[2.8,2.,1.3]).all(1)
 hull=None
 if g:
  hull=local(np.array(g[0])+np.einsum('ij,kj->ki',rot(g[2]),np.array([[x,y,z] for x in [-1,1] for y in [-1,1] for z in [-1,1]])*half(g)),b).round(4).tolist()
 rows.append(dict(name=f'{k} · F{i}',scene=c['scene'],strict=int(s),ok=int(ok),accepted=int(e.extra),road=None if pd.isna(e.road) else int(e.road),error=err,iou=iou,angle=angle,pts=q[ids].round(3).tolist(),half=half(b).tolist(),hull=hull))
rows.sort(key=lambda z:(-z['accepted'],z['name'].split(' ·')[0],int(z['name'].split('F')[1])))
s="""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>EgoFlow · Hai chiều</title><style>body{background:#0a1623;color:#e0edf7;max-width:1100px;margin:3vw auto;padding:0 2vw;font:16px system-ui}select,button{background:#203a51;border:0;color:white;padding:10px;border-radius:6px;font:inherit}b{color:#55e1c0}em{color:#ffbf49;font-style:normal}canvas{width:100%;background:#0f2132;border-radius:12px}p{line-height:1.6}small{color:#aec9da}</style>
<small>EGOFLOW　/　NGHIÊN CỨU NGOẠI TUYẾN　/　HAI MỐC</small><h1>Nháp ở khung V7 bỏ trống</h1>
<button id="prev">←</button> <select id="sel"></select> <button id="next">→</button>　<label><input id="ref" type="checkbox"> <b>Tham chiếu tự động</b></label>
<p id="note"></p><canvas id="plot" width="1600" height="780"></canvas>
<p><em>Cam</em> là hộp thử và điểm trong hộp. Xám là điểm lân cận ngoài hộp. Mọi điểm lấy từ scan LiDAR hiện tại. Hệ trục xoay theo nháp, tỷ lệ ngang dọc bằng nhau trong mỗi hình. Chỉ xem lại, không lưu nhãn.</p><script>const rows="""+json.dumps(rows)+""";const $=s=>document.getElementById(s),sel=$('sel'),ctx=$('plot').getContext('2d');
rows.forEach((v,i)=>sel.add(new Option(v.name+(v.accepted?' · giữ':' · loại'),i)));
function draw(){let v=rows[sel.selectedIndex],h=v.half,fmt=x=>x==null?'—':x.toFixed(3);
$('note').innerHTML=v.scene+'　·　'+(v.iou==null?'Không đủ tham chiếu':v.ok?'Đạt sát điểm':v.strict?'Đạt hình học, trượt độ sát':'Trượt hình học')+'　·　Tâm '+fmt(v.error)+' m　·　Yaw '+fmt(v.angle)+'°　·　IoU '+fmt(v.iou)+'　·　Điểm gần nền '+(v.road??'—');
ctx.clearRect(0,0,1600,780);for(let [x,y,w,H,a,b,label] of [[0,0,930,780,0,1,'Trên'],[930,0,670,390,0,2,'Bên'],[930,390,670,390,1,2,'Trước / sau']]){
ctx.save();ctx.beginPath();ctx.rect(x,y,w,H);ctx.clip();ctx.fillStyle='#acc7d9';ctx.font='23px system-ui';ctx.fillText(label,x+20,y+33);ctx.translate(x+w/2,y+H/2+15);
let scale=Math.min((w-40)/(h[a]*2+2),(H-70)/(h[b]*2+1.4));
for(const p of v.pts){ctx.fillStyle=p.every((z,i)=>Math.abs(z)<=h[i]+.0005)?'#ffbd52':'#809bb1';ctx.fillRect(scale*p[a]-2,-scale*p[b]-2,4,4)}
ctx.lineWidth=2.6;ctx.strokeStyle='#ffbd52';ctx.strokeRect(-scale*h[a],-scale*h[b],scale*2*h[a],scale*2*h[b]);
if($('ref').checked&&v.hull){ctx.strokeStyle='#55e1c0';ctx.setLineDash([7,4]);ctx.beginPath();v.hull.forEach((p,i)=>{for(let j of [1,2,4]){let q=v.hull[i^j];ctx.moveTo(scale*p[a],-scale*p[b]);ctx.lineTo(scale*q[a],-scale*q[b])}});ctx.stroke()}ctx.restore()}}
function step(n){sel.selectedIndex=(sel.selectedIndex+n+rows.length)%rows.length;draw()}
$('prev').onclick=()=>step(-1);$('next').onclick=()=>step(1);$('ref').onchange=sel.onchange=draw;draw()</script></html>"""
(D/'REVIEW.html').write_text(s)
