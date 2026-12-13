# EgoFlow SOL06 · Dự báo, theo dõi và nội suy dài

**Giữ Studio 58942.** Với một mốc, hold global có trung vị **2 bước liền đạt strict**. Tracker mới đọc scan nhưng đạt tới +16 ở **32/205** ca, so **43/205** của hold. Từ hai mốc cách 16 bước, kết hợp hai chiều đạt đủ 15 hộp ở **34/145 đoạn sạch**, Auto và Adaptive Sol 04 cùng **37/145**. Đo geometry hồi cứu. Chưa xác minh độc lập ID cả chuỗi hay thời gian người dùng.

[Horizon và độ dài nội suy](figures/forward-and-interpolation.png) · [Demo](DEMO_VI.html) · [Ca 03/04 và cảnh báo ID](DIAGNOSIS_VI.md)

## Đối chứng đã tái lập

- **Sol 02, đọc archive.** A phát **5.802/25.314** hộp, phương án mở rộng **8.810/25.314**. Hộp ngoài vòng đời nhãn **354 → 765**. Trên 5.759 hộp cùng phát, CV giữ nguyên, CTRV tăng IoU trung bình **0,005581**. **Tái sinh tracker Sol 02** từ scan chung trên **6.897 hộp / 387 ca**, geometry và lý do khớp, sai số tối đa 2,22×10⁻¹⁶.
- **Sol 03, tái sinh.** Đúng 145 đoạn xe con tag moving và mốc đầu đủ 17 frame. Khớp 1.408 cặp sạch/nhiễu kể cả gap 20. Sai khác tổng IoU lớn nhất 5,33×10⁻¹⁵. Trong 580 cặp sạch 4/8/12/16, Auto dùng Linear **538 lần** (251 displacement ngắn, 287 yaw đầu–cuối đổi ít), Hermite **42 lần**. Hermite dùng tangent theo heading mốc và scale theo chord. Trên 42 cặp có Hermite, tọa độ so Linear lệch tối đa 8,38 m.
- **Sol 05, đọc archive.** Sạch B0 **837/1.253 và 97/179 đoạn**, B4 **860/1.253 và 96/179**. Stress nhiễu B0 **12/113**, B4 **11/113** với 10 overlap. Mẫu số này nằm ngoài cohort chính mới. B0/B3/B4 được dựng lại trên từng khoảng SOL06, fallback Auto nếu ngoài phạm vi hoặc bị từ chối.

[Archive](results/archive-checks.json) · [Verify cohort và geometry](results/full/validation.json) · [Tracker Sol 02 và route](results/full/supporting.json)

## P · Dự báo thuần

Strict yêu cầu sai tâm XYZ ≤0,30 m, yaw directed ngắn nhất ≤5°, oriented IoU ≥0,70. Mẫu số +4/+8/+16 là các điểm bắt đầu có đủ chuỗi tham chiếu liên tục. Bảng horizon lưu coverage mọi điểm bắt đầu và lượng hộp ngoài nhãn. Một mốc chưa biết tốc độ, mọi nhánh cold P giữ cùng geometry.

| Điều kiện | Nhánh | Qua +4 | Qua +8 | Qua +16 |
|---|---|---:|---:|---:|
| Cold | Auto preview / hold | 167/354 | 116/308 | 43/205 |
| Warm sạch | A đúng cap | 0/308 | 0/257 | 0/174 |
| Warm sạch | Không cap, cùng geometry A | 161/308 | 83/257 | 26/174 |
| Warm sạch | Hold | 160/308 | 98/257 | 37/174 |
| Warm sạch | CV | 153/308 | 93/257 | 32/174 |
| Warm sạch | Gia tốc tắt dần, cùng độ phủ CV | 164/308 | 97/257 | 39/174 |
| Warm nhiễu | Hold | 26/308 | 16/257 | 7/174 |
| Warm nhiễu | Gia tốc tắt dần | 4/308 | 2/257 | 2/174 |
| Sau mốc +16 | A đúng cap | 35/174 | 0/131 | 0/75 |
| Sau mốc +16 | Hold | 102/174 | 53/131 | 14/75 |
| Sau mốc +16 | Gia tốc tắt dần, hai mốc | 112/174 | 47/131 | 12/75 |

Warm sạch cứu 12 ca, phá 5 so CV tại +16. CI 95% theo 8 log **[−0,48; +9,48] điểm %**. Bỏ log 0103 còn **30/150** so **24/150 CV**, **27/150 hold**. Cùng cap cho A và ứng viên phát đúng **676/4.615** hộp in-life, strict **506 → 510**, +16 cùng 0. Thả cap A phát đủ 4.615 hộp có nhãn, ngoài nhãn **1.430** so 15 ở đúng cap. Hold cold phát **1.396** nháp ngoài nhãn. Ngoài nhãn chưa xác nhận xe đã rời cảnh. Không dùng vòng đời nhãn để dừng dự báo. [CI và coverage](results/full/summary.json) · [Mỗi offset +1 đến +20](results/full/horizons.json)

## T · Theo dõi scan đã đến

| Điều kiện | Nhánh | Qua +4 | Qua +8 | Qua +16 | Hộp strict / có nhãn |
|---|---|---:|---:|---:|---:|
| Cold | Hold | 167/354 | 116/308 | 43/205 | 2.291/5.501 |
| Cold | Sol 02 | 117/354 | 81/308 | 32/205 | 1.870/5.501 |
| Cold | Track giữ template | 128/354 | 80/308 | 32/205 | 1.705/5.501 |
| Warm sạch | Hold | 160/308 | 98/257 | 37/174 | 1.964/4.615 |
| Warm sạch | Sol 02 | 105/308 | 70/257 | 24/174 | 1.550/4.615 |
| Warm sạch | Track giữ template | 120/308 | 56/257 | 21/174 | 1.449/4.615 |
| Sau mốc +16 | Hold | 102/174 | 53/131 | 14/75 | 1.094/2.333 |
| Sau mốc +16 | Sol 02 | 51/174 | 26/131 | 6/75 | 709/2.333 |
| Sau mốc +16 | Track giữ template | 57/174 | 22/131 | 6/75 | 615/2.333 |

Cùng coverage cold, Track bớt overlap so Sol 02 **198 → 172 khung**, **99 → 89 sự kiện**, nhưng hold chỉ **78 khung / 65 sự kiện**. Tracker tiếp tục phát nháp khi mất dấu. So hold, Track phá 11 chuỗi +16 và cứu 0, CI **[−8,00; −3,18] điểm %**. So Sol 02 cứu 2 và phá 2. Nhóm tĩnh đạt +16 **42/79 hold**, **31/79 Track**. Giảm tốc cold **0/15**, quay **0/11** ở +16 với cả hai. Đến +2 Track báo mất dấu ở **326/384** lượt có clock. Cổng tìm lại chưa có bằng chứng đủ mạnh. [Theo maneuver](results/full/maneuvers.json) · [Trạng thái](results/full/failure-reasons.json)

## I · Nội suy hai mốc

Tập 145 có bốn gap. Gap 20 dùng 124 ca đủ điều kiện. Mỗi ô đếm đoạn đạt mọi hộp giữa. Khoảng 16 bước ứng với 15 hộp giữa.

| Gap / mẫu | Sạch Auto / B0 / Combined | Nhiễu Auto / B0 / Combined |
|---|---:|---:|
| 4 / 145 | 116 / 119 / 119 | 17 / 20 / 19 |
| 8 / 145 | 80 / 83 / 80 | 6 / 6 / 3 |
| 12 / 145 | 56 / 57 / 53 | 7 / 7 / 5 |
| 16 / 145 | 37 / 37 / 34 | 1 / 3 / 1 |
| 20 / 124 | 24 / 24 / 23 | 1 / 1 / 1 |

Trên cùng 124 ca, Auto sạch theo 4/8/12/16/20 **106/74/51/32/24**, Combined **109/74/48/30/23**. Auto nhiễu **13/6/6/0/1**, Combined **15/3/4/0/1**. Có gap dài đạt sau gap ngắn trượt, nên không suy “an toàn” từ khoảng oracle dài nhất.

Gap 16 sạch, Linear **37**, Hermite có gate **37**, B3 **35**, B4 **35**, hướng tiến **28**, hướng lùi **27**, chỉ ground trên B4 **36**, Combined+Z **35**. Combined phá **3** đoạn Auto, cứu 0, CI **[−4,84; 0] điểm %**. So B4, mất 1 đoạn sạch và 2 đoạn nhiễu. Ngoài log 0103 sạch Auto/B0/Combined **35/35/32 trên 136**. Cảnh báo overlap sạch Combined **19 khung / 5 sự kiện**, Auto và B0 **0**. Nhiễu Combined **38 / 9**, B0 **0**.

Trên 24 khoảng phụ cùng track, A/B0/Combined ở sạch **8/8/7**, chỉ lệch trái **1/1/1**, chỉ lệch phải **2/3/3**, bias chung **2/2/2**. Chỉnh Z trên B4 chưa vượt A ở gap16. Chèn một mốc thêm, cùng 145 lượt kiểm/mốc, midpoint đạt **66** đoạn sạch sau chia, gợi ý lệch hai chiều **60**. Trên nhiễu **4** và **6**. Mốc thêm dùng oracle mô phỏng.

[Theo khoảng và log](results/full/summary.json) · [Lỗi đầu, khung tệ nhất và phục hồi](results/full/segments.json) · [Nhiễu riêng](results/secondary/summary.json) · [Sai số và đáy P50/P95](results/full/errors.json)

## Chuỗi F0 → F16 → tiếp tục

144 chuỗi ghép cold → mốc +16 → I → restart, 124 có đủ bốn khung sau sửa. I đạt toàn đoạn và T restart đạt +4 ở **8/124** (Auto/A cap), **14/124** (B4/Sol 02), **15/124** (Combined/Track). Nếu đòi T trước sửa cũng đạt liền tới +16, lần lượt **1/124, 3/124, 3/124**. Dữ liệu reference-seeded. Chưa có ca được xác minh độc lập cùng ID cả chuỗi. Mốc F16 không ghi đè dự báo đã niêm phong trước đó.

Inference **2.710** yêu cầu, **183,40 s** trên M4 Pro, RSS ~539 MB. Scorer 15,97 s. 58 yêu cầu chạy lại ở thư mục mới, hash không tính timing khớp. Shapely kiểm 349 cặp quy upright, lệch tối đa 2,73×10⁻¹³. Cảnh báo BLAS xuất hiện ở mã kế thừa, kết quả hữu hạn và khớp rerun. Mini đã phơi nhiễm. Dữ liệu unseen và human validation PENDING.

[Kiểm độc lập](results/full/independent-check.json) · [Dự đoán đã khóa](results/full/predictions.jsonl.gz) · [Chấm từng frame](results/full/frame-scores.jsonl.gz)
