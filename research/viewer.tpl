<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>EgoFlow · Đối chiếu ngoại tuyến</title>
<style>*{box-sizing:border-box}body{margin:2% auto;width:94%;max-width:1420px;background:#0c1621;color:#ecf4ff;font:16px/1.5 system-ui}header,nav,section{display:flex;gap:12px;flex-wrap:wrap;align-items:center}header{justify-content:space-between}button,select{padding:9px 12px;background:#1a3045;color:white;border:1px solid #34526a;border-radius:7px;font:inherit;cursor:pointer}button.on,b{color:#5ef3cf}button.on{border-color:currentColor}h2{letter-spacing:-.5px}small,p{color:#aac2d5}canvas{background:#102132;width:100%;border-radius:9px}main{display:grid;grid-template-columns:1.4fr 1fr;gap:15px;margin:18px 0}section{gap:6px;margin-top:12px}#score{color:#ffcf82}label{padding:6px}input{accent-color:#5ef3cf}@media(max-width:850px){main{grid-template-columns:1fr}}</style>
<header><h2>EgoFlow　<small>Đối chiếu LiDAR</small></h2><small>nuScenes mini　/　Mốc tham chiếu　/　Chưa duyệt tay</small></header>
<nav><select id="caseId"></select><select id="arm"></select><label><input type="checkbox" id="gt"> Tham chiếu xanh</label><select id="camera"></select></nav>
<section id="steps"></section><p id="meta"></p>
<main><div><canvas id="rgb" width="1600" height="900"></canvas><div id="score"></div><p id="note"></p></div>
<div><canvas id="plots" width="800" height="840"></canvas></div></main>
<small>Khung nhìn đặt quanh vị trí tham chiếu để chấm hồi cứu. Hộp cam là nháp. Điểm trắng là scan hiện tại trong vùng lân cận. Dùng ← → để duyệt. Mở Studio bản sao để tự vẽ.</small>
<script>
const D=DATA_HERE, $=s=>document.getElementById(s), C=$('caseId'),M=$('arm'),V=$('camera'),G=$('gt'),R=$('rgb').getContext('2d'),P=$('plots').getContext('2d')
let i=0,ticket=0
Object.keys(D).sort().forEach((k,j)=>C.add(new Option(k+' · '+['Xe tải đứng yên','Bus NUS','Xe vào cua','Xe giảm tốc','Mất quan sát','Người đi bộ','Dự báo từ F19','Nội suy 16 bước'][j],k)))
function init(){i=C.value=='07'?4:0;M.length=0;let opts=C.value=='07'?{bounded:'P · Studio đến F21',extendedCV:'P · CV mở rộng',B:'T · Có scan mới',BZ:'T · Có scan + Z'}:{A:'A · Auto',B:'B · Khớp bề mặt',BZ:'B + Z'};for(let k in opts)M.add(new Option(opts[k],k));V.length=0;V.add(new Option('Theo vật thể',''));for(let k in D[C.value][0].cams)V.add(new Option(k,k));draw()}
function draw(){
const frames=D[C.value],d=frames[i],cam=V.value||d.best,v=d.cams[cam],a=M.value,seq=++ticket
$('steps').replaceChildren(...frames.map((j,n)=>{let b=document.createElement('button');b.textContent='F'+j.f;b.className=n==i?'on':'';b.onclick=()=>{i=n;draw()};return b}))
$('meta').textContent=d.scene+'  /  '+d.tid+'　·　F'+d.f+'　·　'+cam+'　Δ '+v.delta+' ms　·　'+d.pts+' điểm trong hộp tham chiếu'
function lines(ctx,x,fn){for(let k of [a,...(G.checked?['GT']:[])]){if(!x[k])continue;ctx.strokeStyle=k=='GT'?'#5ef3cf':'#ffa543';ctx.lineWidth=ctx==R?4:2.5;ctx.beginPath();x[k].forEach((p,n)=>{for(let h of [1,2,4])if(!(n&h)&&p&&x[k][n+h]){ctx.moveTo(...fn(p));ctx.lineTo(...fn(x[k][n+h]))}});ctx.stroke()}}
R.clearRect(0,0,1600,900);let img=new Image();img.onload=()=>{if(ticket!=seq)return;R.drawImage(img,0,0);lines(R,v.lines,p=>p)};img.onerror=()=>{if(ticket==seq)$('note').textContent='Không tìm thấy ảnh gốc cục bộ'};img.src=v.src
P.clearRect(0,0,800,840)
;[[0,1,'Trên'],[0,2,'Bên'],[1,2,'Trước / sau']].forEach(([u,w,name],j)=>{let m=d.lines.GT,s=Math.min(730/(Math.abs(m[0][u])*2+4),230/(Math.abs(m[0][w])*2+2)),fn=p=>[400+s*p[u],j*280+145-s*p[w]];P.save();P.beginPath();P.rect(0,j*280,800,277);P.clip();P.fillStyle='#cee4f2';for(let p of d.p)P.fillRect(...fn(p),3,3);lines(P,d.lines,fn);P.fillStyle='#69dacb';P.font='22px system-ui';P.fillText(name,20,28+j*280);P.restore()})
let x=d.score[a];$('score').textContent=x?'Lệch tâm '+x[0]+' m　·　IoU '+x[1]+'　·　Yaw '+x[2]+'°　'+x[3]:(C.value=='07'&&d.f>19?'Ngoài cửa sổ Studio · không có dự báo':'Mốc hoặc lịch sử đầu vào')
$('note').textContent= C.value=='05'?'Chẩn đoán trước khi đánh Outside. Không chấp nhận hộp xuyên đoạn mất quan sát.':C.value=='07'?'Lịch sử F15, F17, F19. F+1 là F20. T sử dụng scan mới.':!d.pts?'Không xác nhận hộp chỉ từ RGB.':'Kiểm tra đúng ID, hướng đầu, đáy và vật cản trước khi xác nhận.'
}
C.onchange=init;V.onchange=M.onchange=G.onchange=draw;document.onkeydown=e=>{if(e.key=='ArrowRight'||e.key=='ArrowLeft'){i=Math.max(0,Math.min(D[C.value].length-1,i+(e.key=='ArrowRight'?1:-1)));draw()}};init()
</script></html>
