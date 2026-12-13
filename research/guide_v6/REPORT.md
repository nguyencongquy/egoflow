# EgoFlow V6 · Bản thử LiDAR riêng

**Dùng để kiểm tra, chưa thay V5.** Chạy Open.command để mở phiên mới, giữ cửa sổ Terminal. START.html trỏ đến phiên đang chạy gần nhất. Dữ liệu phiên riêng trong pilot-*. Không phát hành nhãn từ đây.

## Thử trực tiếp

- Cảnh 08 có mốc F13. Nhấn Mốc tiếp theo, mở F29, kiểm tra nháp rồi nhấn K. Kiểm lại F14–F28. Cảnh trống dành cho tự vẽ.
- Cảnh 01 có F12. Sau khi kiểm và lưu F17, chọn Dự báo V6 để xem dịch chuyển XY global tới tối đa bốn bước trong đoạn. Bám +1 V6 đọc scan F18 và cho mở nháp khi đủ căn cứ. Kiểm ID, đáy, hướng và độ che trước K. Hoàn nguyên nếu sai. Không tự lưu dự báo. Đuôi ngoại suy cũ và bộ chọn mốc mặc định giữ nguyên.
- Fit theo điểm cho xem trước. V6 tách chuyển động global khỏi kích thước cụm thấy được, ghép điểm hai mốc sau căn hướng, thử nhiều dịch chuyển, giảm trôi khi gần tĩnh, giảm dần vận tốc dự báo và giới hạn tốc độ quay. Chỉ dùng XYZ để fit. Giữ kết quả V5 khi đủ hỗ trợ. Đây là trạng thái tính lại theo cặp mốc, chưa phải bộ nhớ dài hạn cho cả track. Không dùng mô hình học sâu.
- Không suy hình học từ RGB. Bị che một phần khi còn đủ bằng chứng thì đánh Bị che. Mất hẳn trên các cảm biến thì đánh Ngoài cảnh theo quy ước nhóm. Thiếu LiDAR thì không xác nhận hộp. Cờ tự động không xác minh được ID và che khuất.

## So sánh ghép cặp

183 ID duy nhất, gồm 8 QC, 52 phát triển và 123 kiểm tra sau khi khóa mã. Cả ba thuộc mini đã từng dùng. 175 đối tượng bổ sung dùng hộp thay thế lấy biên điểm trong hộp nuScenes, bỏ lớp đáy 10 cm, giữ yaw gốc, tối thiểu 6 điểm và mỗi chiều 8 cm. Có thể lẫn nền hoặc xe cạnh. Không coi là QC tay độc lập.

Đạt hình học khi sai số tâm XYZ ≤30 cm, yaw ≤5°, IoU 3D ≥0,70 cho ô tô hoặc ≥0,50 cho người và xe hai bánh. Đạt sát điểm còn yêu cầu giao điểm chứa ≥90% mỗi tập và khoảng hở lớn nhất từ điểm chung tới từng mặt ≤10 cm. Khung có tham chiếu nhưng không phát hộp tính trượt. Sai số trung bình chỉ tính cặp cùng phát hộp có tham chiếu.

| Bài thử | V5 → V6 sát điểm | Cứu / hỏng | V5 → V6 hình học |
|---|---|---|---|
| Mốc sạch |1595 → 1595 /1595|0 / 0|1595 → 1595|
| Fit mốc nhiễu mô phỏng |154 → 179 /1595|25 / 0|319 → 351|
| Lệch ngang 2 m |0 → 0 /1595|0 / 0|0 → 0|
| Nội suy hai mốc chuẩn |406 → 429 /1117|35 / 12|641 → 674|
| Hai mốc nhiễu chưa fit |300 → 299 /1117|2 / 3|447 → 445|
| Khoảng 16 bước bổ sung |317 → 321 /1035|20 / 16|509 → 511|
| Dự báo +1 đến +4 |17 → 16 /719|0 / 1|74 → 87|
| Có scan mới +1 |63 → 67 /185|4 / 0|83 → 90|

Nhiễu Gaussian theo trục 25/25/10 cm, yaw 6°, log kích thước 0,06. Cùng seed từng ID và frame. Các bài thử có thể trùng khung, không cộng mẫu. V6 giữ nguyên chính xác từng mốc sạch. Không tự cứu hộp lệch lớn.

- Nội suy chính gồm 9 đoạn QC (05 tách đôi) và 175 đoạn 8 bước. 163/184 đoạn đủ mốc, 1117/1131 vị trí giữa có tham chiếu. QC giữ 51/51, bỏ trống 04 F23–24. X tăng 96 → 99, Z tăng 259 → 279. Đạt toàn đoạn 13 → 15 trên 163. Tâm 0,3144 → 0,2918 m, yaw 1,316 → 1,288° trên 1043 cặp.
- Khoảng 16 bước bổ sung chỉ có 122 track đủ chuỗi gốc, 71 đủ mốc đo, 1035/1065 vị trí chấm được. Cả hai chỉ đạt trọn 1/71. IoU chung 0,6688 → 0,6665. Trên Z, tâm xấu hơn 0,4401 → 0,4441 m. Chưa chứng minh nội suy dài ổn định.
- Dự báo dùng hai quan sát đầu mỗi chuỗi liên tục, không lấy XYZ tương lai. Các chuỗi được chọn hồi cứu theo khả năng chấm. Tâm 0,9139 → 0,7543 m, IoU 0,3196 → 0,3537, yaw 1,162 → 1,183°. Đến +4 tâm 1,3903 → 1,1333 m. Đạt sát điểm liên tục cả bốn chỉ 3/173 ở cả hai. Có scan +1 phát 154 → 167 nháp, cả bốn hộp tăng thêm đến từ chỗ V5 bỏ trống.
- C bỏ ghép điểm và nhận diện đứng yên. Đạt 414 hộp nội suy chính, 286 hộp khoảng dài và 17 dự báo. Nhánh này chỉ có trong I, Inoise, L và P.
- Cảnh báo thử nghiệm khi ≥1 điểm chung với hộp khác hoặc cách mặt đường ước tính ≤8 cm. Nội suy chính có 90/1046 → 80/1078 cờ lẫn vật khác, 137/1044 → 160/1076 cờ nền khi tìm được mặt đường. Loại cả hai cờ và thiếu mặt đường còn 363 → 380 đạt, khoảng dài 290 → 292. Đây là tín hiệu rủi ro, không phải kết luận sai nhãn.
- Chrome chạy 8 cảnh, lấy gợi ý đầu nếu có rồi xác nhận tự động, không sửa. 23/24 hộp nội suy đạt như V5. 08 đạt 17/17 gồm mốc. 06 chỉ 1/3 đúng hình học. Chưa đo người thật, thời gian tiết kiệm hoặc chất lượng toàn bộ 8 cảnh sau chỉnh tay. Endpoint research tắt trong bản sao, không ảnh hưởng kiểm tra pilot.

## Tái lập trong thư mục guide_v6 của dự án

Cần dữ liệu nuScenes mini, mini-rgb, yaw_qc và thư viện cục bộ theo env.sh. ZIP chỉ chứa mã và kết quả, không kèm dữ liệu cảm biến. Chạy trong bản sao cùng cấp nếu muốn giữ kết quả hiện tại.

```bash
source env.sh
shasum -a 256 -c lock.txt
for group in 0 X Z; do py bench.py "$group"; done
py report.py
py verify.py
py risks.py
```

paired.csv có A là V5, B là V6. windows.csv ghi cả thiếu mốc. changes.csv liệt kê thay đổi đạt/trượt. verified.txt đối chiếu phần có lưu V5 theo tâm và đạt/trượt. Phần còn lại chạy lại V5 trong cùng harness. integrity.log so PID, listener và SHA-256 trước sau, trừ phiên, DB, log, cache bytecode và symlink. Không ghi dữ liệu Studio gốc hay V5.
