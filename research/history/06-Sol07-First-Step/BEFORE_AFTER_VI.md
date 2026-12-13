# SOL07 · Benchmark trước và sau

Strict yêu cầu đồng thời sai số tâm XYZ ≤0,30 m, sai số yaw có hướng ≤5° và IoU 3D ≥0,70. Thiếu hộp tính trượt. Hộp giữ mốc có thể đạt strict mà không có cập nhật cảm biến. Tỷ lệ theo track là trung bình mỗi xe có trọng số bằng nhau. CI 95% ghép cặp lấy mẫu lại theo log lái, trên mini đã từng được xem. Xem bảng JSON để đối chiếu theo log, bỏ scene-0103 và các tầng điểm 0, 1–4, 5–11, 12–24 và ≥25. [Protocol](protocol.md) · [Pair summary](results/pairs-summary.json)

## T · Cùng đầu vào và thời điểm chấm

| Nhánh | F1 lịch sử | F1 đủ quan sát | Tỷ lệ theo xe, đủ quan sát | Gần tĩnh | Toàn bộ cặp |
|---|---:|---:|---:|---:|---:|
| Studio hold | 4/50 | 0/602 | 0% | 4.855/4.885 | 5.201/7.229 |
| SOL06 Track, T2 | 4/50 | 14/602 | 0,64% | 3.706/4.885 | 4.005/7.229 |
| B1 hướng trục, 2 Hz | 4/50 | 28/602 | 3,35% | 3.766/4.885 | 4.088/7.229 |
| Isotropic, 2 Hz | — | 23/602 | 2,82% | 3.474/4.885 | 3.772/7.229 |
| T20 | 5/50 | 30/602 | 4,08% | 3.397/4.885 | 3.694/7.229 |
| T20 nhịp 0,18 s | 5/50 | 30/602 | 2,13% | 3.469/4.885 | 3.765/7.229 |

Tập đủ quan sát gồm 102 xe, 9 scene và 491 cặp bước dịch ≥2 m. So với T2, B1 cứu 23/phá 9, T20 cứu 27/phá 11, T20 nhịp 0,18 s cứu 25/phá 9. CI của ba chênh lệch lần lượt **[+0,70; +5,47]**, **[0; +5,97]**, **[+0,33; +9,39]** điểm %. Bỏ 0103 còn 564 cặp, T2/B1/T20/T20 nhịp 0,18 s được 14/27/26/25. Trong 602 cặp, số cập nhật strict / số chấp nhận là 14/329, 28/363, 29/278 và 30/278. Số khung overlap đối thủ tương ứng 5, 6, 1 và 1. Isotropic có 32 overlap dù cùng số tâm danh nghĩa với B1. Đếm overlap theo hộp đối thủ có IoU >0,25 và cao hơn IoU với mục tiêu. Danh tính vẫn chưa được xác nhận độc lập. [Cặp và trạng thái](results/pairs-scores.jsonl.gz) · [Tổng hợp](results/pairs-summary.json)

Ở nhóm gần tĩnh, so T2, B1 cứu 532/phá 472, T20 cứu 168/phá 477, T20 nhịp 0,18 s cứu 143/phá 380. CI mức giảm của T20 **[−7,04; −4,67]** điểm %, nhịp 0,18 s **[−5,64; −3,17]**. So hold, B1 phá 1.089 hộp đang đúng, T20 phá 1.458 và nhịp 0,18 s phá 1.386. Overlap đối thủ ở gần tĩnh lần lượt 135 T2, 276 B1, 151 T20 và 73 nhịp 0,18 s, hold 0. Trong 24 cold controls chọn mù, F1 hold 15/24, T2/B1 14/24 và hai nhánh T20 13/24. [Rollout](results/roll-summary.json) · [Phân tầng sai số](results/details.json)

| Nhánh | F1 strict | +4 strict riêng | +8 strict riêng | +16 strict riêng | +4/+8/+16 strict liên tục |
|---|---:|---:|---:|---:|---:|
| Hold | 4 | 0 | 0 | 0 | 0/0/0 |
| T2 | 4 | 0 | 0 | 0 | 0/0/0 |
| B1 | 4 | 0 | 0 | 0 | 0/0/0 |
| T20 | 5 | 2 | 0 | 0 | 0/0/0 |
| T20 nhịp 0,18 s | 5 | 0 | 0 | 0 | 0/0/0 |

Mẫu số 50 ở mọi cột. Lỗi đầu tiên ở khoảng 0,50 s trung vị. Có 3 ca T20 trở lại strict ít nhất một lần sau lỗi, không có ca T2/B1/T20 nhịp 0,18 s. Đến +16, số khung nghi trùng đối thủ là 20/23/21/21 cho bốn tracker, hold 21. Số sự kiện liền kề lần lượt 17/18/18/18, hold 18. Bảng coverage giữ mẫu số yêu cầu, hộp phát, hộp phát sau vòng đời nhãn, lost và reacquired theo từng offset. Trình xem gắn camera theo timestamp và calibration riêng. Chưa có xác minh ID cấp track. [Coverage theo horizon](results/coverage-horizons.json) · [Rollout và sự kiện](results/roll-summary.json) · [Ảnh kiểm bước đầu](CONTACT_SHEETS_VI.html)

Toàn bộ phát lại cặp chạy 514,72 s, RSS đỉnh 969 MB. P50/P95 thời gian đo trong replay chung là T2 2,30/9,40 ms, B1 6,70/48,41 ms, T20 14,34/98,32 ms và nhịp 0,18 s 1,84/25,38 ms. Số scan đọc trung vị/P95 là 2/2, 2/2, 11/12 và 4/4. Cache dùng chung nên số đo nhánh dùng để đọc chi phí trong replay này, chưa đo latency cold độc lập. [Chi phí](results/pairs-timing.json) · [Log](logs/pairs.log)

## P · Dự báo ghi tại mốc

P0 giữ một hộp đạt 4/50 ở +1. Chiếu 4 m/s theo heading, cấu hình khóa trước, đạt 1/50. Cả hai đạt 0/50 prefix +4, +8 và +16. Không đưa quan sát tương lai vào dự báo. Trong lịch sử 50 mốc, có 22 mốc không có sweep trước đó trong 0,5 s, 8 mốc có 9, và 20 có 10. Phép thử past-only sau benchmark đọc 56 sweep từ 28 origin. Không có origin được nhận trạng thái tin cậy, nên CV và Damped cùng fallback hold, F1 4/50 và prefix +4/+16 đều 0. Mỗi lượt đọc đều trước cutoff F0. [Snapshot dự báo past-only](results/preorigin-predictions.jsonl.gz) · [Tổng hợp](results/preorigin-summary.json)

Sau +4 chỉ có 5/6/5 mốc khởi tạo từ lịch sử cảm biến đáng tin đối với T2/B1/T20 nhịp 0,18 s trong cả tập 74. Hold/CV/Damped cùng 0 prefix ở +4 tiếp theo và +16 tiếp theo. Ở +16 chỉ có 4/5/4 mốc đủ nhãn tương ứng. Trên panel riêng với ba mốc tham chiếu đã biết tới origin, hold/CV/Damped đạt 160/153/164 trên 308 ở +4 và 37/32/39 trên 174 ở +16. Panel này có dữ liệu mốc tham chiếu, khác warm thuần cảm biến. [Warm từ mốc](results/confirmed-warm-summary.json) So trên cùng origin, lịch sử và đồng hồ. Các nhánh có cap được tính theo hộp thật sự phát.

| Khởi động lại từ F16 đã xác nhận | Prefix +4 | Prefix +16 |
|---|---:|---:|
| Hold | 102/174 | 14/75 |
| CV | 101/174 | 13/75 |
| Damped | 112/174 | 12/75 |
| Propagation A có cap | 35/174, phát 68 | 0/75, phát 0 |
| Propagation A bỏ cap | 106/174 | 12/75 |

203 lần restart khớp đầu ra dự báo SOL06 khi phát lại. Ở +4, so cùng 174 hộp phát, Damped hơn hold 10 prefix. Lợi ích mất tại +16. A có cap vẫn phát 47 hộp ngoài đời nhãn ở các offset được kiểm, hold/CV/Damped bỏ cap 847 mỗi nhánh. Đây là dự báo global lưu sẵn, tách khỏi chuỗi tracking. [Dự báo và coverage](results/forecast-summary.json) · [Restart đã niêm phong](results/restart-predictions.jsonl.gz)

## I · Nội suy giữ hai mốc

1.422 yêu cầu, 92.034 hộp/phương án được chấm trên các panel chính và ca kiểm, sáu nhánh. Các nhánh Linear/Auto/B0/B4/Combined được tái chấm từ kho niêm phong và phát lại mới trên toàn bộ 1.422 yêu cầu. Từng đầu ra và chẩn đoán khớp chính xác. Bilateral suy luận mới. [Phát lại baseline](results/fresh-baselines.json) Exact match cho hai đầu và cùng instance trong từng yêu cầu. Mẫu nhiễu lịch sử dùng lại đúng. Không đưa nhãn người giả định vào tập. [Paired episodes](results/intervals-episodes.json) · [Sai số XYZ, yaw, Z, đáy và IoU](results/details.json)

| Gap và điều kiện | N | Linear | Auto | B0 | B4 | Combined | Bilateral |
|---|---:|---:|---:|---:|---:|---:|---:|
| gap12 clean | 145 | 56 | 56 | 57 | 56 | 53 | 53 |
| gap16 clean | 145 | 37 | 37 | 37 | 35 | 34 | 33 |
| gap20 clean | 124 | 24 | 24 | 24 | 24 | 23 | 23 |
| gap4 clean | 145 | 116 | 116 | 119 | 119 | 119 | 119 |
| gap8 clean | 145 | 79 | 80 | 83 | 83 | 80 | 80 |
| gap12 noise | 145 | 7 | 7 | 7 | 7 | 5 | 5 |
| gap16 noise | 145 | 1 | 1 | 3 | 3 | 1 | 1 |
| gap20 noise | 124 | 1 | 1 | 1 | 1 | 1 | 1 |
| gap4 noise | 145 | 18 | 17 | 20 | 20 | 19 | 19 |
| gap8 noise | 145 | 6 | 6 | 6 | 5 | 3 | 3 |

Gap 16 sạch, Bilateral thay 13 khung so Combined, mất một đoạn và cứu 0. So Auto và B0, mất 4 đoạn và cứu 0. CI Bilateral so Combined là [−3,45; 0] điểm %. Bỏ log 0103, Bilateral 31/136 và Combined 32/136. Bản nhiễu thay 42 khung, cùng 1/145 như Combined và Auto, dưới B0 3/145. Cả Bilateral và Combined có 19 khung nghi trùng đối thủ, 5 sự kiện sạch, và 38 khung, 9 sự kiện nhiễu. Auto/B0 có 0. Khi hai hướng yếu hoặc bất đồng, Bilateral giữ hộp Combined. Tất cả 50 điểm bắt đầu chuyển động đều khớp panel lịch sử. Ở gap16, **0/50** cả sáu nhánh cho sạch lẫn nhiễu. Ở gap4 sạch Auto 24 và B0/Combined/Bilateral 28. Nhiễu tương ứng 6/8/5/5. [Paired gains, losses và CI](results/intervals-summary.json) · [Tập 50](results/moving50/intervals-summary.json)

### Ca 03 và 04

- **03 · 0103, F8→F23.** Auto/B0 đạt 0/14 hộp bên trong. B4/Combined/Bilateral đạt 3/14, cùng lỗi đầu F9 và IoU thấp nhất tại F11. Bilateral giữ prior ở F15 và F16. F15 sai XY 0,889 m, yaw 23,35°, IoU 0,458. Thay riêng tâm hoặc yaw vẫn trượt. Thay cả hai bằng tham chiếu trong bộ chấm đưa IoU lên 0,888. F16 sai XY 0,333 m và yaw 11,78°, cùng vượt strict. Cổng hai hướng chưa đưa ra sửa chữa đủ tin cậy.
- **04 · 0103, F4→F20.** Auto/B0 đạt 0/15 hộp bên trong, Combined/Bilateral 3/15. Với Combined/Bilateral, lỗi đầu F6, tệ nhất F7. F7 rơi về prior. F16, F18, F19 có thiếu hỗ trợ được kế thừa, cần tách khỏi lỗi Z. F12 sai XY 0,218 m, sai Z −0,227 m, XYZ 0,315 m và IoU 0,597. Thay Z tham chiếu riêng đưa IoU lên 0,784, qua strict. Fit nền cục bộ bị bác, dz=0, nên giữ prior. Không sửa cao độ cho F7 bằng căn chỉnh oracle.
- **Ca kiểm.** 0655 giữ 14/39 hộp strict ở cả sáu nhánh. Bus giữ 0/9. Đếm rival trong toàn panel, bao gồm 0103 và 0916, là chỉ báo nhầm liên kết. Contact sheet chỉ xác minh trực quan các tình huống F1 và chưa xác nhận ID ở các ca overlap dài. [Chẩn đoán từng khung và phép thế oracle](results/named-diagnostics.json) · [Từng hộp, điểm và prior](results/intervals-predictions.jsonl.gz)

## Kiểm độc lập

Đối chiếu 334 cặp hộp với giao polygon Shapely nhân giao chiều cao, sau chuẩn hóa yaw như tracker, sai khác IoU lớn nhất 3,91×10⁻¹³. Kiểm lại ngưỡng trên toàn bộ điểm chấm. Phát lại độc lập 10 cặp và 4 đoạn, kết quả trùng khi bỏ số đo thời gian. Các thử nghiệm kiểm ảnh hưởng scan tương lai, mốc tương lai và nhãn I, cùng phép đổi tọa độ. Nguồn MINI đã lộ qua các vòng trước. Chưa đo thời gian thao tác annotator hoặc kiểm thử trên log chưa từng xem. [Verification](results/verification.json) · [Tests](logs/tests.log)

### Kiểm nguyên nhân và danh tính sau khi niêm phong

Ở ca 03 F15–F16, hai hướng Bilateral tách nhau khoảng 23 m và 63–65°; nhánh ngược thiếu điểm ở cả hai khung. Đây là bất đồng lớn hơn nhiều so ngưỡng 0,45 m và 6°. Đầu ra giữ Combined. Ở ca 04 F16–F19, nhánh xuôi đã hết cửa sổ **4,2 s** từ trạng thái tin cậy. Mã legacy dùng chung nhãn sensor_missing cho hết cửa sổ và thiếu file. Các scan ở đây có mặt. Nhánh ngược thiếu điểm ở F16–F18 và mặt yếu ở F19. Do đó cần tách hết hạn trạng thái khỏi mất dữ liệu. [Chẩn đoán hai hướng](results/named-hypotheses.json)

0103 F18 và 0916 F11 có IoU với xe cạnh **0,691** và **0,679**, IoU với mục tiêu **0**. CAM_FRONT_LEFT và CAM_BACK_RIGHT tương ứng cho thấy hộp phủ phía xe cạnh, nhất quán với LiDAR. Hai ca có bằng chứng nhầm liên kết ở khung kiểm. Danh tính xuyên cả sự kiện và phần còn lại của cohort vẫn chưa xác minh thủ công. [Ảnh camera và BEV](RIVAL_REVIEW_VI.html) · [Điểm overlap](results/rival-review.json)

Kiểm trực tiếp điểm raw trên **7.609** hộp GT duy nhất khớp metadata từng hộp. Đủ **602/602** cặp quan sát theo ngưỡng hai đầu. Tập lịch sử vẫn **24** hộp F1 rỗng và **42** hộp dưới 12 điểm. [Raw point audit](results/point-count-verification.json)

Studio preview được đối chiếu theo world hold tạm từ một mốc trong nguồn đóng băng. Preview không ghi keyframe. Auto là phép so nội suy offline theo routing của bản sao, còn A là ngoại suy có cap. Toàn bộ 23.128 hash tệp nguồn và bản ghi listener trước/sau khớp. [Bằng chứng toàn vẹn](INTEGRITY_VI.md)
