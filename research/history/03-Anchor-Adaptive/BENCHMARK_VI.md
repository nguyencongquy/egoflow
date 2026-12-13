# EgoFlow 58942 · Chất lượng mốc và nội suy

**Giữ 58942.** Trên mốc nhiễu, Logistic 10% dự báo rủi ro 7,08%, nhưng **1.864/2.348 đoạn được chọn trượt strict (79,39%)**. Trên mốc sạch, **410/2.522 (16,26%)** trượt so với 7,14% dự báo. Mẫu số chỉ gồm cạnh có hộp giữa, được chọn có xác suất và không vượt biên tham chiếu. [Theo mức rủi ro](results/checkpoints.json)

## Khả năng chạy lại

- **Tái sinh** smoke và full trên hai bản sao. Mười ma trận cạnh, 58.688 dòng chấm, rollout A/B, review và các bảng chính khớp lịch sử khi bỏ timing. Lần đầu verifier so hai phạm vi hash khác nhau vì manifest đầy đủ chứa dependency frontend. Chạy lại với cùng phạm vi thành công. Giữ log lỗi và hash đầy đủ để kiểm riêng. [Parity](results/parity.json) · [Lỗi verifier ban đầu](logs/full-original-B.log) · [Xác minh lại](logs/full-verifier-retry.log)
- **Chấm độc lập.** Shapely xác nhận IoU upright trên 256 hộp, sai khác tối đa 1,11×10⁻¹². Scorer dùng pose đủ hướng cho so sánh cặp. Khi thay nhãn ẩn, 14 dự đoán và thứ tự review giữ nguyên. P1 mới chỉ nhận đồng hồ cảnh, mốc xác nhận và LiDAR ở mốc. Mini có 10 scene, 8 log, 404 scan. Bản RGB có 2.424 ảnh. Trainval có metadata và checkpoint, 0 scan, 0 ảnh. 113 cảnh từng được xem. Bằng chứng là hồi cứu. [Scorer](full/independent-check.json) · [Cảm biến](results/sensor-inventory.json) · [Phơi nhiễm](full/member-exposure-audit.json)
- **Strict** yêu cầu tâm XYZ ≤0,30 m, yaw ngắn nhất ≤5°, IoU 3D ≥0,70 hoặc ≥0,50 theo cấu hình nhóm nhẹ. Min IoU 0,95 đo riêng. Tỷ lệ toàn đoạn cần có hộp giữa và tất cả đạt. Hộp thiếu tính trượt. Mốc đặt tay giữ trong mẫu số, không nhận điểm tự động. Overlap xe khác chỉ là chỉ báo. [Protocol](protocol.md)

## P0 · Kiểm mốc

20.537 lượt điều kiện ghép cặp trên 119 cửa sổ xe con và 3 ca mốc tay. Thử từng trục dọc/ngang/Z, yaw, W/L/H, sai lớp, lật 180°, lẫn xe lân cận, theo phía mốc và độ lớn. Lượt lặp dùng chung track. Baseline chạy lại đúng generator và seed lịch sử. Cohort mới dùng cùng phân phối và seed theo instance.

| Nhiễu kết hợp | Hộp giữa đạt / 833 | Lượt kiểm mốc |
|---|---:|---:|
| Auto từ mốc sạch | 522 | 0 |
| Auto từ mốc nhiễu | 194 | 0 |
| Cảnh báo | 194 | 60 |
| Xem trước dịch có chặn | 198 | 60 |
| Giả lập sửa một nửa sai số khi được cảnh báo | 250 | 60 |
| Oracle sửa đủ hai mốc | 522 | 238 |

Tổng 1.071 hộp yêu cầu mỗi nhánh gồm 238 mốc. Quy tắc gọi kiểm **55/238** mốc sạch, bỏ sót **139/185** mốc nhiễu bị chấm lỗi. Thay mốc trái bằng xe bên cạnh ra **0/462** hộp đạt, bỏ sót **58/66** mốc sai. Lật 180° ra **0/833**, bỏ sót **102/119** mốc lật. Một mặt thấy thiếu thông tin theo chiều dọc mặt và đầu–đuôi. Không tìm thấy cặp sửa hình học cùng keyframe qua hai revision liên tiếp để ước lượng nhiễu thật. Giữ ca tay riêng. [Các trục](results/anchor-by-axis.json) · [Góc, độ dịch và phía mốc](results/anchor-summary.json) · [Lịch sử snapshot](results/snapshot-audit.json)

## P1 · Chọn khoảng

| Lịch mốc sạch | Hộp tự đạt / 14.672 | Mốc | Hộp cần sửa | Lượt nhảy |
|---|---:|---:|---:|---:|
| Chọn trên development | 8.846 | 3.824 | 2.002 | 3.510 |
| Sáu bước | 9.163 | 3.305 | 2.204 | 3.000 |
| Tốc độ/yaw lịch sử | 9.168 | 4.497 | 1.007 | 4.155 |
| Tám bước | 8.869 | 2.732 | 3.071 | 2.458 |
| Logistic 10% | 8.027 | 5.413 | 1.232 | 5.031 |
| Hybrid kiểm mốc + lịch sử | 8.216 | 5.659 | 797 | 5.278 |

- Hybrid không qua sáu bước hoặc tốc độ/yaw về tự đạt và tổng mốc+sửa. Hybrid có tỷ lệ toàn đoạn cao hơn trong tập đoạn ngắn hơn đã chọn, **3.328/3.781**. Trên mốc nhiễu, hybrid **2.753/14.672**, sáu bước **3.098/14.672**, tốc độ/yaw **3.136/14.672**. Với một mốc, hybrid chỉ gợi ý vị trí kiểm để đặt mốc thứ hai, tốc độ chưa biết. Rủi ro hybrid trả về null. Cấu hình Linear của clean-scene-0916 ở snapshot sống được ghi riêng với điều kiện Auto. [Lịch và CI](full/rollout-summary.csv) · [Từng log](results/schedules-by-log.csv) · [Nhật ký trước khi mở mốc](results/jump-decisions.jsonl.gz)
- Hòa vốn ở cùng chất lượng cuối giả định. Gọi A là giá đặt mốc, E là giá sửa hộp, J là giá nhảy. Tốc độ/yaw thắng sáu bước khi **1.197E > 1.192A + 1.155J**. Hybrid thắng sáu bước khi **1.407E > 2.354A + 2.278J** và thắng tốc độ/yaw khi **210E > 1.162A + 1.123J**. Chưa tính đọc scan và chờ render. Nếu A và J ngang nhau, các ngưỡng E/A lần lượt 1,96, 3,29 và 10,88. Chưa đo thời gian người dùng.
- **Oracle 687 khoảng.** Mốc đầu xa nhất đạt trung vị 7 bước / 3,499733 s trên sạch, 2 bước / 0,950012 s trên nhiễu. Sạch 53 khoảng không có cặp đầu đạt, nhiễu 328. Số khoảng phi đơn điệu ở bất kỳ điểm đầu / đúng điểm đầu là **211/54 sạch**, **535/181 nhiễu**. Liệt kê hết cặp. DP chính xác trên đồ thị cạnh độc lập, còn mô hình dùng mốc kề phải chạy lại sau khi chèn. [Oracle](results/checkpoints.json) · [Đường cong](full/gap-curve.csv)

## P1 · Xếp đoạn và chọn frame

- **644 đoạn, 4.345 hộp, 1.316 lỗi.** Cùng 869 lần kiểm, pooled motion phát hiện **692**, center disagreement **694**, displacement **674**, midpoint **310**. Pooled motion chỉ phục vụ **134/644** đoạn. Chia theo scene, motion **453**, yaw **483**, midpoint **336**. Motion với tie theo tâm thời gian phát hiện 481. Đảo ID theo scene được khoảng 429–470 ở 90% lượt mô phỏng. Có **505/644** đoạn và **3.432/4.345** hộp có disagreement bằng 0. Một lượt/đoạn, motion **161/644**, motion tie theo midpoint **244/644**, midpoint **247/644**. [Độ nhạy tie và 10/20/40%](results/tie-sensitivity.json) · [Cùng recall](full/qc-budget.csv)
- **Bắt buộc chèn mốc.** Midpoint và 58942 gap **3.192/5.633** hộp tự đạt. Benefit **3.197/5.633**, chênh +0,089 điểm %, CI 95% theo log **[−0,039; +0,220] điểm %**. Có 10 đoạn tốt lên và 7 đoạn tệ đi. [Paired](full/review-paired.csv)
- **Ba lượt, chỉ chèn khi sai.** 395 khoảng, 8.347 hộp yêu cầu, 1.185 lần kiểm mỗi policy. Trên mốc sạch, midpoint còn **722 lỗi / 344 mốc thêm**, tuần tự hai tầng **753 / 337**, batch **679 / 355**. Batch giảm 43 lỗi [−86; 0] theo log, thêm 11 mốc. Cùng 311 mốc thêm, batch **812 lỗi / 1.060 lượt kiểm**, midpoint **815 / 1.102**, tuần tự **819 / 1.103**. Trên nhiễu và cùng 711 mốc thêm, batch **2.719 lỗi**, midpoint **2.681**. Không thấy lỗi mới ngoài đoạn tách trong replay này. Đối chứng lịch sử ba lượt 58942 gap **185 lỗi / 464 mốc** và benefit **211 / 456** có ngân sách mốc khác. [Ghép ngân sách](results/review-matched-budgets.json) · [Log trước chấm](results/long-review-choices.jsonl.gz) · [Replay lịch sử](full/review-selective.jsonl.gz)

## P2 · Adaptive đa giả thuyết

Bản độc lập đọc đủ LiDAR, đưa vào global theo pose của scan, gom ô 0,55 m trong bán kính 13 m, fit mặt thấy, cố định kích thước, thêm trạng thái vắng quan sát. Giữ hai đường khác nhau theo cost Viterbi bậc hai, chạy hai chiều và làm mượt theo timestamp với hai mốc cố định. Một giả thuyết lấy min cost từng frame từ cùng bộ ứng viên. Giữ Auto trên đoạn gần tĩnh theo gate. Xe bus articulated nằm ngoài nhánh xe con.

| Đầu vào | Auto strict | Một giả thuyết | Đa giả thuyết | Đề xuất đa giả thuyết | Hộp được cứu / bị làm hỏng |
|---|---:|---:|---:|---:|---:|
| Sạch, 179 đoạn | 795/1.253 | 813/1.253 | 837/1.253 | 84/1.253 | 43 / 1 |
| Nhiễu, 179 đoạn | 302/1.253 | 268/1.253 | 333/1.253 | 106/1.253 | 31 / 0 |
| Mốc tay, 3 đoạn | 0/38 | 6/38 | 0/38 | 0/38 | 0 / 0 |

- Có 358 mốc, mẫu số đầy đủ **1.611** hộp mỗi điều kiện sạch/nhiễu. Đoạn đạt sạch **94 → 97/179**. Trên 84 mục tiêu sạch cả hai nhánh cùng đề xuất, Auto **20/84**, một giả thuyết **51/84**, đa giả thuyết **62/84**. Nhiễu trên 105 mục tiêu giao nhau **15/105, 39/105, 46/105**. CI thay đổi tỷ lệ tự đạt theo log sạch **[+1,25; +5,59] điểm %**, nhiễu **[+0,85; +4,06] điểm %**. Proxy overlap cạnh tranh bằng 0 cho Auto và đa giả thuyết, tăng lên 55 sạch và 179 nhiễu với một giả thuyết. Chưa xác minh ID độc lập. Nhánh Z có gate nền cục bộ và giữ tổng strict. Latency P50/P95 gồm Auto, đọc scan, fit và chạy hai chiều, có cache. Sạch **1,34/34,61 ms**, nhiễu **7,57/42,71 ms**. [Theo log, CI, P50/P95 sai số, IoU, coverage](results/adaptive-summary.json)
- **0655.** F0/F40 **14/39**, thêm F20 **38/38**, 11 mốc **30/30**. Midpoint cũng chọn F20. Oracle từ F0 đạt xa nhất F25. Một lịch ba mốc tối ưu là F0/F9/F40. Hai đầu gần tĩnh vẫn có biến thiên ở giữa. [Replay](full/egoprop-track41.json)
- **Bus 0916.** Mốc tay Bendy, tham chiếu Rigid. Hai mốc F0/F10 **0/9 strict**, IoU TB **0,5231**. Thêm F5 cho **3/8 strict**, IoU TB **0,7901**. Tracker F0-only trước đó từ chối F6 vì nhập nhằng, sau đó chấp nhận F10 dù sai tâm 9,66 m, IoU 0,049. Kết quả này thuộc tracker cũ. [Regression](results/regression-details.json) · [Tracker cũ](results/retrospective-fitting-audit.json)
- **03/08.** Một instance. Báo cáo revision 20 từ nhãn tay ghi **0,0887 → 0,7414**, **11/14** đạt IoU 0,70. Thiếu source Adaptive gốc và snapshot đó. Tập catalog rev3 ở đây trùng tham chiếu nuScenes khi chấm. Auto **0/14 strict**, IoU TB **0,0987**. Một giả thuyết **3/14**, IoU TB **0,4353**. Đa giả thuyết giữ nguyên Auto vì đường thắng thiếu quan sát ở cả 14 khung. [F16/F20/F21](results/regression-details.json) · [Chiếu camera](results/named-camera-projection.json)
- **04.** Auto thực thi Linear, giữ đúng hai tâm F4/F20. Trượt **15/15**, IoU TB **0,0624**. F12 sai 8,08 m, hộp Auto có 0 điểm, hộp tham chiếu có 13 điểm, bốn trạng thái ứng viên. Tốc độ tham chiếu giảm từ 5,16 m/s F8 qua 3,65 ở F12 xuống 1,25 ở F16. Trạng thái thiếu thắng toàn đoạn dù biên chi phí 35,20, nên biên cost lớn không đủ xác nhận xe. Chưa có bằng chứng xác nhận ID switch. Thêm F12 trong replay lịch sử vẫn **0/14 strict**. [Ứng viên, điểm LiDAR và method](results/named-sensor-diagnostic.json)
- **Fit và tĩnh.** Chấm lại 744 perturbation xe từ geometry archive, dedup instance/sample/box. **225 đề xuất, 48 xấu**. Nhánh chặt hơn **1/51 xấu** là số tài liệu và thiếu proposal để so cùng độ phủ. Tập riêng 666 hộp Auto có **171** hộp bị full fit làm xấu. Tracker cũ có **637/659** lượt thua gần tĩnh. [Chấm lại](results/archive-offset-rescore.json) · [Audit cũ](results/retrospective-fitting-audit.json)

## Đối chứng và giới hạn

EgoProp tái sinh độc lập đủ **598 track / 11.869 hộp** trên đúng năm scene, mỗi lịch 0,5/1/2/4/8 s. Ở 4 s có 2.247 mốc, 7.701 hộp tự đạt, 0 thiếu và 0 ngoài đời. T22 OpenScene dùng một log, nhãn tự động và tám camera, giữ ngoài so sánh. CVAT và đo thao tác PENDING. Giới hạn khác gồm thiếu history rev20, không đủ cặp sửa mốc thật, mini đã phơi nhiễm, P2 thiên về xe con và chưa có xác nhận ID nhiều cảm biến. BLAS in cảnh báo matmul. Giữ log và kiểm parity, hữu hạn ở đầu ra quan sát. [EgoProp](full/egoprop-five-scenes.csv) · [Protocol người dùng](CVAT_PROTOCOL_VI.md)

Kuznetsova gợi ý chọn khung tuần tự và đo thời gian thật. Qi và Auto4D gợi ý tách tĩnh/động và cố định kích thước vật thể cứng. SOTracker và M²-Track gợi ý prior chuyển động và hình học. Patchwork++ gợi ý kiểm nền cục bộ. Đây là chuyển ý tưởng. T09/T15/T22 từ kit Cao Tự Động cung cấp quy ước và đối chứng, không nhập mã kit. [Kuznetsova](https://arxiv.org/abs/2012.12554) · [Qi](https://arxiv.org/abs/2103.05073) · [Auto4D](https://arxiv.org/abs/2101.06586) · [SOTracker](https://arxiv.org/abs/2103.06028) · [M²-Track](https://arxiv.org/abs/2203.01730) · [Patchwork++](https://arxiv.org/abs/2207.11919)

### Giới hạn kiểm thử còn lại

Chưa chạy thử người thật, chưa có parity chức năng CVAT tại đúng bộ sensor, chưa có log mới ngoài dữ liệu đã xem. Thiếu phiên Adaptive rev20 và output proposal của nhánh Smart Fit 51, vì vậy không có tái hiện nguyên bản hoặc so hai ngưỡng fit tại cùng độ phủ. Ca bus được kiểm rollback và score nhưng chưa có bản P2 cho thân articulated. Sửa một nửa là mô hình tham chiếu và cảnh báo giữ nguyên geometry. P0 chưa chạy mô hình hiệu chỉnh mới vì số cặp sửa tay phù hợp bằng 0. Một số tổ hợp vòng đời/import/export/CAM và giá trị đề xuất được kiểm qua suite hoặc bản xuất, chưa replay đầy đủ trong cùng luồng Chrome. Không có kết quả ở những phần này.

[Bảng calibration theo log, số mốc, khoảng, chuyển động, abstention, overshoot](results/selected-risk-by-stratum.csv)
