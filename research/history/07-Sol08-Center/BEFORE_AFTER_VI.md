# SOL08 · Benchmark ghép cặp P, T và I

Strict dùng XYZ ≤0,30 m, yaw có hướng ≤5° và IoU 3D ≥0,70, trên số thực không làm tròn. Thiếu hộp trong đời nhãn tính trượt. Số đo ID dựa trên overlap chỉ là cờ nghi vấn, trừ các khung đã kiểm hình. Bảng raw có kết quả theo log, trọng số đều theo track, CI bootstrap theo log, điểm ghép cặp và bỏ toàn log của scene-0103. Tất cả log mini đã lộ ở các vòng trước. Kho trainval cục bộ có metadata và kết quả trước đây, không tìm thấy scan kèm nhãn trên log mới để kiểm độc lập. Unseen và thao tác annotator còn **PENDING**.

## T · Cùng thời điểm chấm ở 2 Hz

| Nhánh | 602 cặp đủ điểm | Trong đó 491 bước ≥2 m | 4.885 cặp gần tĩnh | 7.229 cặp mọi điều kiện |
|---|---:|---:|---:|---:|
| Studio hold | 0 | 0 | 4.855 | 5.201 |
| SOL07 T2 | 14 | 4 | 3.706 | 4.005 |
| SOL07 B1 | 28 | 18 | 3.766 | 4.088 |
| SOL07 T20 | 30 | 21 | 3.397 | 3.694 |
| SOL07 T20-time | 30 | 14 | 3.469 | 3.765 |
| SOL08 rank | **73** | **57** | 3.806 | 4.167 |
| SOL08 guard | 52 | 37 | 4.752 | 5.145 |

Rank dùng đúng shortlist B1, cứu 52 và phá 7 cặp đủ điểm so B1. Guard cứu 37 và phá 13. CI 95% của chênh lệch lần lượt **[+4,87; +12,74]**, **[+2,46; +7,14]** điểm %. Đều trọng số theo xe, B1/rank/guard đạt **3,35% / 8,81% / 5,77%** trên 102 xe, chín scene. Bỏ 0103, cùng 564 cặp, B1/rank/guard đạt 27/68/48. Rail giữ số lượng coarse và thay một phần pose gần trục, đạt 68/602, thấp hơn rank 73/602. Bản fixed yaw đã sửa so sánh margin cùng thang điểm đạt 67/602. Hai biến thể này chỉ chạy cùng 829 cặp chẩn đoán, không dùng để kết luận hiệu quả trên 7.229. Việc sửa fixed không đổi các arm khác.

Trên nhóm gần tĩnh, rank phá **1.049** hộp hold đang đúng của **185** xe và guard phá **103** hộp của **62** xe. Guard giảm mạnh tác hại so B1 nhưng vẫn giảm **2,11 điểm %** so hold, CI **[−2,86; −0,98]** điểm %. Ngưỡng nhóm này là bước XY thật <0,10 m; không bảo đảm từng xe đang đỗ lâu. Trên 602 cặp, cập nhật strict / cập nhật chấp nhận là B1 **28/363**, rank **73/403**, guard **52/148**. Nhóm gần tĩnh tương ứng **482/1576**, **602/1656**, **41/144**. Guard có 21 khung nghi trùng đối thủ trên gần tĩnh, B1 276 và hold 0. Toàn bộ cặp guard có 32 cờ nghi vấn, hold 1. Cả các hộp giữ lại và hộp đã chỉnh đều nằm trong mẫu số. [Mọi nhóm và CI](results/pairs-summary.json) · [Điểm từng frame](results/pairs-scores.jsonl.gz)

## T · Giữ xe qua các mốc

| Lịch sử 50 | Prefix +1 | Prefix +4 | Prefix +8 | Prefix +16 | Strict riêng +4 |
|---|---:|---:|---:|---:|---:|
| Hold / T2 / B1 | 4 | 0 | 0 | 0 | 0 |
| SOL07 T20 | 5 | 0 | 0 | 0 | 2 |
| SOL07 T20-time | 5 | 0 | 0 | 0 | 0 |
| Rank 2 Hz | 6 | 0 | 0 | 0 | 0 |
| Guard 2 Hz | 6 | 0 | 0 | 0 | 0 |
| Guard 20 Hz | 4 | 0 | 0 | 0 | 1 |

Hai nhánh 20 Hz SOL07 cứu hai ca khác nhau. SOL08 rank và guard 2 Hz cứu hai hộp so hold ở F1, đều mất strict trước +4. Lỗi đầu tiên trung vị khoảng 0,50 s. Rank, guard và guard20 mỗi nhánh có 1 ca về strict sau lỗi trước +16, B1 không có. Theo clock roster đến +20 hoặc hết scene, mỗi nhánh phát 989 hộp với 39 lần ngoài đời nhãn ở nhóm 50. Trong 24 cold controls, F1 hold/guard/guard20 đều 15, B1 14. [Rollout và recovery](results/roll-summary.json) · [Coverage](results/roll-coverage.json)

Panel SOL08 F0-only chọn **262** điểm bắt đầu (đối tượng chú thích tại mốc để làm seed, template F0 ≥16 điểm). Không dùng điểm F1 hay vòng đời về sau khi chọn. Có 261/239/88 ca đủ nhãn tới +1/+4/+16. Prefix +4 hold **109/239**, B1 **13/239**, guard **97/239**, guard20 **91/239**. Tới +16 tương ứng **19/88**, **0/88**, **17/88**, **14/88**. Tăng mạnh so B1 chủ yếu đến từ giữ hộp cũ, không có ca guard cứu thêm so hold ở +4. Guard nghi overlap **31 khung/26 sự kiện** qua +4, hold 26/25. [F0-only và coverage](results/roll-summary.json)

## P · Báo cáo dự báo riêng

Cold P giữ global F0 đạt **4/50** ở +1, 0/50 ở +4/+8/+16. Trong pha dự báo không đọc LiDAR sau mốc hay pose ego tương lai. Warm lập dự báo mới sau **+4** từ cập nhật tin cậy của từng tracker, chưa xem scan tiếp theo. Trên 50 ca, B1 có 5 origin đủ nhãn tiếp tới +4, guard có 1, guard20 có 1. Hold/CV/Damped cùng 0 prefix ở +4/+8/+16 trong các nhóm đó. Không có origin chung guard/B1 trên 50. Guard20 chung 1, cả hai cùng trượt. Trong F0-only tại +4 tiếp theo, guard có 2 origin đủ nhãn, guard20 có 4, mỗi nhóm 0 pass. B1 có 83 origin, hold/CV/Damped đạt 5/4/4. Mẫu matched và popup coverage giữ mẫu số riêng, chưa đủ đo lợi ích của lịch sử tâm. [Warm matched](results/warm-matched.json) · [Dự báo niêm phong](results/roll-predictions.jsonl.gz)

## I · Nội suy giữ hai đầu

Center-Bilateral chạy guard từ hai đầu. Khi hai hướng không đủ support hoặc không đồng thuận thì giữ SOL07 Bilateral. Khi qua cổng chọn một hướng có support tốt hơn, giữ Z và kích thước incumbent. Hai đầu nguyên giá trị số. Trên 1.422 yêu cầu có **một** hộp thay đổi và không đổi số đoạn strict ở các panel chính.

| Gap và điều kiện | Mẫu số | Auto | SOL04 B0 | SOL06 Combined | SOL07 Bilateral | SOL08 |
|---|---:|---:|---:|---:|---:|---:|
| 4 sạch | 145 | 116 | 119 | 119 | 119 | 119 |
| 8 sạch | 145 | 80 | 83 | 80 | 80 | 80 |
| 12 sạch | 145 | 56 | 57 | 53 | 53 | 53 |
| 16 sạch | 145 | **37** | **37** | 34 | 33 | 33 |
| 4 nhiễu | 145 | 17 | 20 | 19 | 19 | 19 |
| 8 nhiễu | 145 | 6 | 6 | 3 | 3 | 3 |
| 12 nhiễu | 145 | 7 | 7 | 5 | 5 | 5 |
| 16 nhiễu | 145 | 1 | **3** | 1 | 1 | 1 |

Trên 50 ca khớp, sạch SOL08 có 28/7/0/0 và nhiễu 5/1/0/0 ở bốn gap. Tất cả control cũng 0/50 gap16. SOL08 mất 4 đoạn và cứu 0 so Auto/B0 gap16 sạch. Bỏ 0103 còn 31/136 SOL08, 35/136 Auto/B0. So cùng 2.175 hộp bắt buộc, SOL08 có 1.019 hộp ngoài strict, XYZ P50/P95 0,232/4,681 m, yaw 0,143/7,541°. Sai số đáy có dấu P50/P95 +0,009/+0,324 m; tuyệt đối 0,098/0,410 m; 427 hộp cao và 345 thấp hơn tham chiếu >0,15 m, giống Bilateral và Auto/B0. Có 19 khung nghi trùng xe, 5 sự kiện sạch và 38 khung, 9 sự kiện nhiễu, giữ nguyên từ SOL07 Bilateral. Auto/B0 có 0 ở cả hai panel. [Bảng I và corrections](results/intervals-summary.json) · [Lỗi đáy và IoU](results/intervals-errors.json)

- **0103 F0 → F4.** Bản SOL07 T20-time cứu F1 với XY 0,212 m, yaw 2,46°, IoU 0,705. Tới F2 XY 0,338 m. F3/F4 yaw 8,66°/9,47°. F4 XY 0,152 m và IoU 0,756, sai yaw riêng đã đủ làm trượt. Guard mới không duy trì cứu này.
- **Ca 03 F8–F23.** SOL08 fallback F15/F16. F15 XY 0,889 m, yaw 23,35°, IoU 0,458; F16 XY 0,333 m, yaw 11,78°. Phép thế tham chiếu SOL07 cho thấy F15 cần sửa XY và yaw cùng lúc.
- **Ca 04 F4–F20.** F7 lệch XY 5,004 m, IoU 0. F12 lệch XY 0,218 m và đáy −0,227 m, XYZ 0,315 m. SOL07 đã kiểm phép thế Z đưa IoU lên 0,784 và fit nền bị bác. F16–F19 vẫn fallback; F17 riêng lẻ đúng, F16/F18/F19 lệch XY 5,924/3,189/1,627 m. Audit SOL07 phân biệt hết cửa sổ trạng thái tin cậy với file thiếu. [Bảng ca](results/case-checks.json) · [Ảnh kiểm độc lập](CONTACT_SHEETS_VI.html)

## Chi phí và kiểm tra

Smoke 10 cặp mất 1,44 s. Chạy 7.229 cặp mất 165,53 s, RSS tối đa 849 MB. Rank có trace P50/P95 7,89/48,81 ms, đọc hai scan. Roll 336 ca mất 92,70 s. Guard 2 Hz đọc trung vị 21 scan, guard20 60, độ trễ rollout trung vị 49,32/118,29 ms. Nội suy 1.422 yêu cầu mất 52,35 s, RSS 923 MB. Các lượt đọc dùng cache trong mỗi job và các job có thể chồng thời gian, nên đây là chi phí replay chứ chưa phải latency độc lập trong Studio.

Bộ chấm độc lập đối chiếu thêm 413 mẫu upright với Shapely, sai IoU tối đa 3,72×10⁻¹³. Phát lại 18 yêu cầu, khớp khi bỏ timing. Sáu kiểm thử bao phủ scan và mốc tương lai, tag/ID/nhãn, khóa hai đầu, yaw wrap, đổi hệ tọa độ khi ego quay và fallback scan thiếu. [Kiểm chứng](results/verification.json) · [Tests](logs/tests.log)
