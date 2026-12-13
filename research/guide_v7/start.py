from pathlib import Path
import json,sys
base=Path('live.log').read_text().split()[0]
assert base.startswith('http://127.0.0.1:') and '58942' not in base
cases=json.load(open('cases.json'))[:8]
s="""<!doctype html><html lang="vi"><meta charset="utf-8"><title>EgoFlow · Thử nghiệm LiDAR</title><style>body{font:16px system-ui;background:#0c1828;color:#e0edf9;max-width:1000px;margin:5vh auto;padding:16px}a{color:#56e8c1;text-decoration:none}a:hover{text-decoration:underline}td,th{padding:15px 12px;border-bottom:1px solid #30405a;text-align:left}small{color:#a3bcd3}table{width:100%;margin-bottom:2rem}p{line-height:1.6}strong{color:#f3c286}</style><small>EGOFLOW　/　STUDIO V7　/　BẢN SAO CỤC BỘ</small><h1>Chọn vật thể để thử</h1><p>Thử cảnh 08 trước. Chọn <strong>Mốc tiếp theo</strong>, mở khung đề xuất, kiểm đúng vật thể, đáy, hướng và mức che rồi bấm K. Các mốc gợi ý đều cần kiểm tra. Rà đoạn V7 là thử nghiệm, chưa tốt hơn kiểm giữa đoạn. Chỉ thêm mốc khi thấy sai và có đủ điểm. Dự báo và bám +1 giữ V6. Chưa xác minh ID tự động.</p><table><tr><th>Ca</th><th>Cửa sổ</th><th>Có mốc đầu</th><th>Tự vẽ</th><th>Đối chứng</th></tr>"""
for c,n in zip(cases,['Xe tải','Bus NUS','SUV vào cua','Đổi tốc','Bị che','Người đi bộ','Sedan','Toyota']):
 k=c['id']
 s+=f"<tr><td>{k} · {n}</td><td>F{c['a']}–F{c['b']}</td>"
 for arm,l in [('v7','Có hỗ trợ'),('v7-blank','Trống'),('control','Studio gốc')]:
  s+=f'<td><a href="{base}scenes/{arm}-{k}">{l} ↗</a></td>'
 s+='</tr>'
Path('START.html').write_text(s+"""</table><p>Đo phiên lưu thao tác và nhãn cục bộ. Chỉ dùng hai cột có cùng mốc đầu để so sánh. Cột Trống dùng để luyện. Khi xong bấm Kết thúc đo. Không phát hành nhãn từ bản thử.</p><a href="REPORT.md">Benchmark V6 và V7</a></html>""")
