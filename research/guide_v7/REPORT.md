# V7 • Nghiệm thu bản thử LiDAR

Chạy Open.command để tạo phiên độc lập mới. START.html mở phiên mới nhất. Giữ nguyên Studio 58942, V5 và V6. Kiểm tra PID, listener và hash nguồn trong integrity.log. Không so hash phiên pilot, cơ sở dữ liệu, bytecode, symlink và log. Không ghi nhãn vào ba bản trước.

## Cách thử

- Cảnh 08 có mốc F13. Chọn Mốc tiếp theo, mở F29, kiểm đúng vật thể, đáy, hướng và che khuất trước khi nhấn K. Kiểm lại F14–F28. Có thể tự vẽ trong cột Trống.
- Fit theo điểm tạo nháp. Kiểm ba mặt chiếu trước K. Hộp lệch sang xe khác phải chọn lại cụm. Tại mốc cuối, Rà đoạn V7 chỉ đề xuất vị trí cần nhìn lại. Đừng thêm mốc nếu hộp đã đúng.
- Dự báo V6 chỉ báo dịch chuyển từ hai mốc trước. Bám +1 V6 dùng scan tiếp theo để tạo nháp. Không lấy RGB để suy hình học. Không xác nhận khi thiếu điểm. Đánh Bị che nếu che một phần và đủ căn cứ, Ngoài cảnh khi mất hẳn theo quy ước nhóm. Xác minh danh tính thủ công.

## Cấu hình

V7 kế thừa chuyển động V6. Ước lượng mặt đường từ vành ngoài footprint, kiểm số điểm và độ trải ngang. Tính ngưỡng theo phần dư mặt phẳng, giới hạn 6,5–11,5 cm. Tách thành phần liên thông bằng khoảng cách theo mật độ điểm, kiểm cụm chính. Khi nội suy, chỉ sửa thành viên cụm nếu hai đầu gần nhau và ít đổi hướng. Giữ dải điểm rời trong vùng hỗ trợ, thêm điểm khi cả hai mốc cùng hỗ trợ. Với xe đổi hướng mạnh, chủ yếu dùng lọc nền. Fit lại theo biên điểm scan hiện tại, giữ hướng cũ. Không huấn luyện mô hình mới. Không dùng tham chiếu tương lai để dự báo.

Vòng thử đầu làm hỏng 12/51 hộp QC khi tách cụm. Đã loại cấu hình đó. Thư mục trial ghi kết quả đầu trên QC và X. Khóa mã trước lượt cuối trên 8 QC, 52 X và 123 Z. Đã thấy Z khi nghiên cứu V6, nên không gọi đây là tập độc lập. Việc chọn giữ forward V6 thực hiện sau khi xem benchmark.

## So sánh hộp đạt cả hình học và độ sát điểm

| Bài | V6 | V7 thử | Cứu / hỏng | Bản demo |
|---|---:|---:|---:|---|
| Mốc sạch |1595|1595|0 / 0|V7|
| Fit nhiễu mô phỏng /1595 |179|199|20 / 0|V7|
| Lệch ngang 2 m /1595 |0|0|0 / 0|Chọn lại cụm|
| Nội suy chính /1117 |429|460|42 / 11|V7|
| Hai đầu nhiễu chưa fit /1117 |299|299|4 / 4|V7|
| Nội suy 16 bước bổ sung /1035 |321|357|41 / 5|V7|
| Dự báo +1 đến +4 /719 |16|16|0 / 0|V6|
| Bám scan +1 /185 |67|66|0 / 1|V6|

Chấm tâm XYZ ≤0,30 m, yaw ≤5°, IoU ≥0,70 cho xe ô tô hoặc ≥0,50 cho người và xe hai bánh. Giao điểm cần chứa ≥90% mỗi tập và hở mỗi mặt ≤10 cm. Số đo tính theo khung, có lặp vật thể giữa các bài. Hộp thiếu khi có tham chiếu tính trượt. Xác nhận từng mốc sạch V7 không dịch. Lệch ngang lớn vẫn có thể sinh gợi ý sai, 31 trường hợp thay đổi sai số tâm so V6. Không tự xác nhận.

- Hai đầu sạch gồm 9 đoạn QC và 175 đoạn 8 bước. 163 đủ mốc, 1117/1131 vị trí chấm được. QC giữ 51/51. X 99 → 100, Z 279 → 309. Trọn đoạn 15 → 15/163, 28 ID tốt lên, 9 giảm. Hộp đạt hình học 674 → 681.
- Bài dài riêng có 122 chuỗi gốc, 71 đủ hai đầu, 55 đủ cả đoạn để chấm, 1035/1065 vị trí có tham chiếu. Hộp đạt hình học 511 → 540. Trọn đoạn 1 → 1/71, tương ứng 1/55 nếu chỉ xét đủ tham chiếu. 12 ID tốt lên, 56 ngang, 3 giảm. Sai số tâm chung 0,4077 → 0,4008 m. Yaw giữ nguyên. Không có thay đổi số nháp phát ra ở hai bài nội suy.
- Tách ảnh hưởng trên nội suy chính và dài. V6 → chỉ lọc nền → V7 đầy đủ lần lượt 429 → 446 → 460 và 321 → 338 → 357. Chênh lệch cuối bao gồm cả tách cụm và fit biên. Không thể quy toàn bộ lợi ích cho riêng tách cụm.
- Cờ nền là ≥1 điểm cách mặt đường ước lượng ≤8 cm. Chính 160 → 123/1076, dài 160 → 114/934, fit nhiễu 196 → 164/1587. Cờ giao điểm với hộp lân cận tương ứng 80 → 80, 96 → 95, 47 → 49. Sau khi loại cả hai cờ và thiếu mặt đường, số đạt chính 380 → 409, dài 292 → 320, fit 154 → 170. Cờ không khẳng định đúng ID. Mặt đường chấm và thuật toán dùng chung hàm ước lượng trên vùng khác nhau. Ba mặt phẳng mô phỏng giữ 400/400 điểm vật thể, không giữ điểm đường ở mỗi lần.
- Forward thử giảm vận tốc khi bề mặt thấy được biến đổi. Tâm trung bình 0,7543 → 0,7704 m. Đạt liên tục bốn bước 3/173 ở cả hai. Bám +1 thử lọc nền mất một hộp. Cả hai giữ V6 trong Studio.
- Thử thêm tối đa một mốc tham chiếu lý tưởng trên 71 đoạn dài. Giữa đoạn dùng 71 mốc, tăng ròng 69 hộp khác, phá 33. Rà đoạn V7 dùng 63 mốc, tăng ròng 53 hộp khác, phá 45. Cả hai đạt 2 đoạn trọn vẹn. Ngân sách đã dùng khác nhau. Không thay đề xuất mặc định. Chưa đo người thật hoặc thời gian.
- Chrome tự động thử gợi ý đầu và lưu khi có nháp trên 8 cảnh. 23/24 hộp nội suy đạt, như V6. Cảnh 08 đạt 17/17 gồm mốc và trạng thái che. Cảnh 06 chỉ đạt hình học 1/3. Kiểm lại 01, 08 sau khi chuyển forward về V6. Endpoint research tắt có 404 dự kiến, không ảnh hưởng pilot.
- 175 ID ngoài QC dùng biên điểm trong hộp nuScenes, bỏ lớp đáy 10 cm và giữ yaw gốc. Chưa có Panoptic hoặc kiểm tay độc lập cho các điểm này. Chưa chứng minh giảm công sức, cải thiện ID hay tổng quát sang log mới.

## Tái lập trên máy dự án

ZIP chỉ chứa mã và báo cáo. Cần dữ liệu, module cùng cấp và môi trường Python theo env.sh. Giải nén vào thư mục mới cùng cấp. Không chạy ghi đè phiên đang demo.

```bash
source env.sh
shasum -a 256 -c lock.txt
for g in 0 X Z; do py bench.py "$g"; done
py report.py
py verify.py
py risks.py
py evaluate_review.py
py release.py
py check.py
```

paired.csv dùng A cho V6 và B cho V7 thử. C chỉ là đối chứng lọc nền ở I, Inoise và L. demo-paired.csv có cột demo áp dụng quyết định giữ V6 ở P và T. verified.txt đối chiếu 9.016 dòng về số đo, trạng thái phát và đạt. changes.csv liệt kê cả hộp cứu được lẫn hỏng. review.csv lưu từng phép thử mốc thêm.
