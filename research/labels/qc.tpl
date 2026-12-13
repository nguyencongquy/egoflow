<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Kiểm nhãn LiDAR · 8 cảnh</title>
<style>*{box-sizing:border-box}body{background:#091521;color:#e2edf8;font:16px/1.55 system-ui;margin:2.5% auto;width:94%;max-width:1500px}header,nav,section{display:flex;align-items:center;gap:12px;flex-wrap:wrap}header{justify-content:space-between}header b{font-size:23px}button,select{font:inherit;background:#13283a;color:white;padding:8px 12px;border-radius:8px;border:1px solid #33536a;cursor:pointer}button.on,strong{color:#57e5bd}button.on{border-color:#57e5bd}small,p{color:#acc0d3}section{gap:5px;margin:18px 0}main{display:grid;grid-template-columns:1.35fr 1fr;gap:16px}canvas{background:#0e2031;width:100%;border-radius:9px}#badge{font-size:18px;color:#ffc27c}label{cursor:pointer}input{accent-color:#f78b42}nav{margin-top:20px}@media(max-width:870px){main{grid-template-columns:1fr}}</style>
<header><b>EgoFlow　/　Kiểm nhãn LiDAR</b><small>8 cảnh · 79 hộp đã lưu · 3 Outside · 2 thiếu căn cứ</small></header>
<nav><select id="sel"></select><select id="cam"></select><label><input type="checkbox" id="gt"> Hộp nuScenes gốc màu cam</label><label><input type="checkbox" id="zoom"> Phóng vùng vật thể</label></nav><section id="steps"></section>
<main><div><canvas id="rgb" width="1600" height="900"></canvas><p id="desc"></p><b id="badge"></b><p id="detail"></p></div><canvas id="plot" width="780" height="915"></canvas></main>
<small>Mốc hiệu chỉnh riêng từng khung, không phải nội suy. Điểm trắng nằm trong hộp, xám ở ngoài. Mặt chiếu căn theo trục hộp gốc. Dùng ← → để duyệt. Chưa nghiệm thu độc lập.</small>
<script>
const D=DATA_HERE,$=k=>document.getElementById(k),S=$('sel'),C=$('cam'),R=$('rgb').getContext('2d'),P=$('plot').getContext('2d')
let i=0,t=0
Object.keys(D).sort().forEach((k,j)=>S.add(new Option(k+' · '+['Xe tải trắng','Bus NUS','SUV vào cua','Sedan giảm tốc','Xe bị che','Người đi bộ','Sedan bạc','Toyota dừng lại'][j],k)))
C.add(new Option('Theo vật thể',''));Object.keys(D['01'][0].cams).forEach(n=>C.add(new Option(n,n)))
function draw(){
let frames=D[S.value],d=frames[i],r=d.r,n=C.value||d.best,c=d.cams[n],tick=++t
$('steps').replaceChildren(...frames.map((x,j)=>{let b=document.createElement('button');b.className=i===j?'on':'';b.textContent='F'+x.r.frame+({outside:' ○',insufficient:' ?',partial:' ◐',heavy:' ◐'}[x.r.state]||'');b.onclick=()=>{i=j;draw()};return b}))
$('desc').textContent=r.scene+' · '+r.instance.slice(0,8)+'　F'+r.frame+'　'+n+'　Δ '+c.dt+' ms'
$('badge').textContent={full:'Quan sát rõ',partial:'Che một phần',heavy:'Che nhiều',outside:'Outside · đã ngắt hộp',insufficient:'Thiếu bằng chứng LiDAR · không lưu hộp'}[r.state]
$('detail').textContent=d.lines.fit?'Điểm trong hộp '+r.raw_ref+' → '+r.raw_new+'　·　Dịch dọc / ngang / cao (cm) '+[r.dx,r.dy,r.dz].map(v=>Math.round(100*v)).join(' / ')+(r.used_z=='True'?'　·　Có ước lượng nền':'　·　Giữ Z gốc'):'Không có hộp được xác nhận. Nút màu cam chỉ bật tham chiếu gốc để so sánh.'
function lines(ctx,ls,fn){for(let k of ['fit',...($('gt').checked?['ref']:[])]){let a=ls[k];if(!a)continue;ctx.beginPath();ctx.strokeStyle=k=='fit'?'#53ffd0':'#ff9e40';ctx.lineWidth=ctx==R?4:2;ctx.setLineDash(k=='ref'?[9,6]:[]);a.forEach((p,m)=>{for(let v of [1,2,4])if(!(v&m)&&p&&a[m+v]){ctx.moveTo(...fn(p));ctx.lineTo(...fn(a[m+v]))}});ctx.stroke()}}
R.clearRect(0,0,1600,900);R.canvas.dataset.ready='0';let im=new Image()
im.onload=()=>{if(tick!=t)return;let points=c.lines.ref.filter(Boolean),x=0,y=0,k=1
if($('zoom').checked&&points.length){let u=points.map(q=>q[0]),v=points.map(q=>q[1]);k=Math.max(1,Math.min(6,1200/(Math.max(...u)-Math.min(...u)),670/(Math.max(...v)-Math.min(...v))));x=Math.max(0,Math.min(1600-1600/k,(Math.min(...u)+Math.max(...u))/2-800/k));y=Math.max(0,Math.min(900-900/k,(Math.min(...v)+Math.max(...v))/2-450/k))}
R.drawImage(im,x,y,1600/k,900/k,0,0,1600,900);R.canvas.dataset.ready='1';lines(R,c.lines,p=>[(p[0]-x)*k,(p[1]-y)*k])}
im.src=c.url;P.clearRect(0,0,780,915)
;[[0,1,'Trên'],[0,2,'Bên'],[1,2,'Trước / Sau']].forEach(([u,v,label],j)=>{P.save();P.beginPath();P.rect(0,j*305,780,303);P.clip();let k=Math.min(735/(2*d.size[u]+1.1),255/(2*d.size[v]+.8)),fn=p=>[390+p[u]*k,j*305+167-p[v]*k];for(let p of d.p){P.fillStyle=p[3]?'white':'#758c9e';P.fillRect(...fn(p),3,3)}lines(P,d.lines,fn);P.font='19px system-ui';P.fillStyle='#53ffd0';P.fillText(label,15,j*305+25);P.restore()})}
S.onchange=()=>{i=0;C.value='';draw()};C.onchange=$('gt').onchange=$('zoom').onchange=draw;document.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();i=Math.max(0,Math.min(D[S.value].length-1,i+(e.key=='ArrowLeft'?-1:1)));draw()}};draw()
</script></html>
