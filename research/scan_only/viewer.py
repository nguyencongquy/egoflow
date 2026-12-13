from pathlib import Path
Path('QC.html').write_text('''<!doctype html><html lang="vi"><meta charset=utf-8><meta name="viewport" content="width=device-width,initial-scale=1"><title>LiDAR · Kiểm tra biên hộp</title>
<style>body{background:#091623;color:#e3eff7;font:16px/1.5 system-ui;max-width:1060px;margin:3vh auto;padding:0 16px}select,button{background:#203950;color:white;font:inherit;padding:6px 12px;border:1px solid #44647b;border-radius:6px;margin:3px}svg{background:#102538;border-radius:10px;width:100%}section{display:grid;grid-template-columns:1fr 1fr;gap:12px}p{color:#b7cede}b{color:#5ce5ce}label{color:#ffb36a}small{color:#adcfec}@media(max-width:680px){section{display:block}}</style>
<small>EG0FLOW　 /　 LI DAR　 /　 BẢN NHÁP</small><h2>Kiểm tra biên hộp theo scan hiện tại</h2>
<select id="scene"></select><button id="prev">←</button><select id="fr"></select><button id="next">→</button>　<label><input type=checkbox checked id="compare"> Hộp cũ nét đứt</label>
<p id="stats"></p><section id="panels"></section>
<p><b>Xanh</b> · Biên điểm đã chọn　 ⬤ Trắng · Điểm đưa vào phép fit　 <span style="color:#849eb6">⬤ Xám · Điểm lân cận</span></p>
<p>Giữ trục hộp cũ. Kích thước thay đổi theo phần quan sát được. Kiểm tra điểm lẫn từ nền hoặc xe bên cạnh trước khi dùng. Phím ← → để đổi khung.</p>
<script>
const D=DATAHERE, el=id=>document.getElementById(id),s=el('scene'),f=el('fr')
for(let k of Object.keys(D).sort())s.add(new Option('Cảnh '+k,k))
function loadScene(){f.length=0;D[s.value].forEach(({row:r})=>f.add(new Option('F'+r.frame,r.frame)));draw()}
function draw(){
const {row:r,fit,old,h,p}=D[s.value][f.selectedIndex]
el('stats').textContent=fit?'Dài '+r.old_length+' m → '+r.new_length+' m　 ·　 '+r.points+' điểm chọn　 ·　 '+r.extra_inside+' điểm khác trong hộp mới':r.state==='outside'?'Outside · Không vẽ hộp':'Thiếu dữ liệu · Không vẽ hộp'
el('panels').innerHTML=[[0,1,'Trên'],[0,2,'Bên'],[1,2,'Trước / sau']].map(([i,j,t])=>{
let a=Math.min(466/(2*h[i]+1.2),291/(2*h[j]+1)),x=q=>255+a*q[i],y=q=>178-a*q[j]
function box(b,color,dash){if(!b)return '';let [l,u]=b;return '<rect fill="none" stroke="'+color+'" stroke-width="1.6" stroke-dasharray="'+dash+'" x="'+x(l)+'" y="'+y(u)+'" width="'+(x(u)-x(l))+'" height="'+(y(l)-y(u))+'"/>'}
return '<svg viewBox="0 0 510 340">'+p.map(q=>'<circle cx="'+x(q)+'" cy="'+y(q)+'" r="'+(q[3]?1.6:1.1)+'" fill="'+(q[3]?'white':'#637d94')+'"/>').join('')+(el('compare').checked?box(old,'#ffb36a','6 5'):'')+box(fit,'#45ebcd','none')+'<text x="12" y="22" fill="#acf">'+t+'</text></svg>'}).join('')
}
function move(n){f.selectedIndex=Math.max(0,Math.min(f.length-1,f.selectedIndex+n));draw()}
s.onchange=loadScene;f.onchange=el('compare').onchange=draw;el('prev').onclick=()=>move(-1);el('next').onclick=()=>move(1)
document.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();move(e.key==='ArrowLeft'?-1:1)}}
s.value='03';loadScene();f.value='17';draw()
</script></html>'''.replace('DATAHERE',Path('plot.json').read_text()).replace('EG0FLOW','EGOFLOW').replace('LI DAR','LiDAR'))
