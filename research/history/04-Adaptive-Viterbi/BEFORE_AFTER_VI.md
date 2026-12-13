# Adaptive đa giả thuyết và Viterbi · Kết quả trước/sau

**Giữ Studio 58942.** Mở rộng ứng viên và bỏ tọa độ giả trong khung thiếu quan sát cứu được ca 03 và 04, nhưng chỉ **3/14** và **3/15** hộp đạt strict. Nhánh làm mượt B4 tăng số hộp đạt trên tập lịch sử sạch, từ **837 lên 860/1.253** so với Sol 04. Tiêu chí chính giảm từ **97 xuống 96/179 đoạn đạt toàn bộ**. Hai tập stress cũng giảm một đoạn đạt so với Sol 04. Không có cơ sở triển khai.

## Đối chứng và phạm vi

A là đường Auto trong mã phục vụ 58942, chạy trên bản sao với cùng mốc, sample và timestamp. B0 là Sol 04 offline Adaptive giữ nguyên. Đã tái sinh từ scan toàn bộ 362 lượt đoạn, so 362 bản quyết định và chấm lại độc lập 10.332 dòng geometry. Hai artifact khớp khi bỏ cột latency/cache. Chương trình hiện tại giữ mốc lịch sử tay, Auto setting được dùng riêng cho benchmark. Sol 04 Rigid-car gate loại bus 0916, Bendy ở mốc tay và Rigid ở tham chiếu. 0655 F0/F40 giữ Auto **14/39**, IoU **0,6935**. Bus F0/F10 **0/9**, IoU **0,5231**. Nhánh mới giữ đúng hai đối chứng. [Parity](results/before/parity.json) · [Mốc và kết quả từng frame](results/named/scores-frames.jsonl.gz)

Tập lịch sử gồm 179 đoạn 8 bước, 1.253 hộp giữa và 358 mốc mỗi điều kiện. Tập stress 113 instance, một cửa sổ mỗi instance, gồm 24/24/21/16/15/13 đoạn ở gap 4/8/12/15/16/18. Có 1.141 hộp giữa và 226 mốc mỗi điều kiện. Ưu tiên instance ngoài tập cũ, cho phép cùng instance nếu cửa sổ rời nhau. Loại 521 đối tượng ngoài tập xe con, 74 xe con thiếu cửa sổ rời. Còn 203 track hợp lệ ngoài cỡ mẫu đã khóa. Stress sạch gồm 61 gần tĩnh, 13 đổi tốc, 3 cua, 55 che khuất nặng, 63 có xe gần và 86 có khung rất thưa. Các nhóm chồng nhau, dùng nhãn để phân tích sau khi khóa dự đoán. Nhóm cua nhỏ, chưa suy rộng từ ba đoạn. [Cohort](results/full/cohort.json) · [Theo độ dài/độ khó](results/full/stress-strata.json)

Tất cả mini là hồi cứu. Hai ca 03/04 chung scene-0103, dùng để chẩn đoán. Tóm tắt chuyển giao loại toàn bộ log này, còn 7 log đã từng phơi nhiễm. Trainval local không có scan/RGB, gồm metadata và cache phát hiện đã kiểm kê. Không fit trọng số hoặc chọn best arm trên mini. Chưa có xác nhận độc lập ngoài tập. [Protocol](protocol.md) · [Từng log và CI](results/full/summary.json)

## Benchmark chính

Mỗi ô ghi **hộp đạt strict / đoạn đạt toàn bộ**. Mẫu số tương ứng nằm trong tiêu đề cột. Strict gộp XYZ ≤0,30 m, yaw ≤5° và oriented IoU ≥0,70, có tính fallback. Hộp tự đạt trên toàn bộ yêu cầu dùng mẫu số 1.611 (lịch sử) và 1.367 (stress) gồm mốc. Có 0 hộp yêu cầu thiếu ở mọi nhánh đo. Không tính thành công cho mốc.

| Nhánh | Lịch sử sạch 1.253 / 179 | Lịch sử nhiễu 1.253 / 179 | Stress sạch 1.141 / 113 | Stress nhiễu 1.141 / 113 |
|---|---:|---:|---:|---:|
| A · Auto | 795 / 94 | 302 / 13 | 835 / 76 | 309 / 10 |
| B0 · Sol 04 multi | 837 / 97 | 333 / 14 | 850 / 77 | 338 / 12 |
| B0 · Một giả thuyết | 813 / 85 | 268 / 10 | 809 / 69 | 248 / 6 |
| B0 · Multi + Z | 837 / 97 | 333 / 14 | 850 / 77 | 338 / 12 |
| B1 · Lưới cũ + skip-edge, bậc hai | 833 / 95 | 339 / 14 | 844 / 75 | 332 / 10 |
| B1 · Lưới cũ + skip-edge, Huber | 833 / 95 | 339 / 14 | 844 / 75 | 332 / 10 |
| B2 · Lưới mới + decoder cũ | 842 / 96 | 334 / 14 | 849 / 77 | 340 / 12 |
| B3 · Lưới mới + skip-edge | 851 / 95 | 343 / 14 | 844 / 75 | 345 / 10 |
| B4 · Thêm làm mượt | 860 / 96 | 352 / 14 | 848 / 76 | 356 / 11 |
| B4 · Đổi gate cục bộ | 860 / 96 | 351 / 14 | 848 / 76 | 356 / 11 |
| B4 · Gate + Z | 860 / 96 | 351 / 14 | 848 / 76 | 356 / 11 |

[Đồ thị toàn đoạn](figures/whole-segment.png) · [Theo đoạn/instance](results/full/scores-segments.csv) · [Từng frame](results/full/scores-frames.jsonl.gz) · [Dự đoán, đường đi và cost](results/full/predictions.jsonl.gz)

- **So cùng độ phủ.** Trên 82 hộp sạch cả B0 và B4-smooth cùng đề xuất, A/B0/B4 đạt **19/61/57**. Trên 103 hộp nhiễu là **15/46/47**. Stress sạch trên 42 hộp là **20/35/32**. Stress nhiễu trên 87 hộp là **24/58/56**. Cải thiện toàn mẫu một phần đến từ độ phủ đề xuất khác nhau. B4-smooth đề xuất 126 hộp sạch, đạt 89, 37 trượt; B0 đề xuất 84. B4-smooth làm hỏng **4** hộp sạch vốn đạt ở A, B0 làm hỏng **1**. Số giảm IoU >0,05 là **10** và **4**. Số đoạn đạt min IoU 0,95 là **35** ở cả B0/B4-smooth trên lịch sử sạch và **23** trên stress sạch; hai nhóm nhiễu là 0.
- **Chuyển giao.** B4-smooth so A trên sạch hơn hai đoạn, CI bootstrap 95% theo log **[0,00; +2,48] điểm %**. So B0 kém một đoạn **[−2,11; 0,00] điểm %**. Ngoài log 0103 sạch có 159 đoạn, B4-smooth **81/159**, B0 **82/159**. Stress sạch ngoài log này cả hai **61/95**. Stress nhiễu ngoài log này cả hai **11/95**. Có một track đóng góp 61,9% số hộp cải thiện dương của B4 so B0 trên stress nhiễu, trước khi trừ lỗi mới. Bảng xuất có paired delta từng log, 2.000 bootstrap, leave-one-log-out, XY/XYZ/yaw P50/P95, mean/worst IoU, proposal-only và giao độ phủ.
- **Bảo vệ xe tĩnh và ID.** Không sửa trường hợp vào gate gần tĩnh theo hai mốc. Trong nhóm gần tĩnh theo tham chiếu của stress sạch, mới **572/588 strict**, A và B0 **574/588**; hai hộp bị hỏng do nhóm này rộng hơn gate hai mốc. Trên stress nhiễu, **10** output B4-smooth có overlap với xe khác cao hơn xe cần gán, so **0** của A/B0 theo proxy đã khóa. Trên nhiễu lịch sử tương ứng **5** và **0**. Overlap chỉ là tín hiệu kiểm ID. Chưa đối chiếu ID độc lập.
- **Nhiễu riêng, cùng 168 hộp giữa mỗi nhóm.** A/B0/B4-smooth lần lượt **105/112/114** lệch trái, **112/118/120** lệch phải, **14/26/28** bias chung, **0/9/6** lệch yaw. 24 track mỗi nhóm, cùng track lặp giữa các nhóm, không cộng thành mẫu độc lập.
- **Tác động từng thay đổi.** Trên 658 khung sạch đủ điều kiện, recall strict ứng viên **129 → 159 trước prune → 152 sau prune**. Tiêu chí đoạn không tăng tương ứng. Huber và bậc hai ở B1 cho cùng tổng strict cả bốn cohort. B4-smooth tăng 9 hộp sạch so B3 nhưng cũng làm 5 raw observation từng đạt bị trượt trước gate. Gate mới và road-Z không tăng số đoạn đạt. Chạy bổ sung đã đăng ký riêng sau kết quả chính. Rival vật lý chính xác cho cùng kết quả B3. Làm mượt chung XY/yaw cho **859/1.253 sạch** và **353/1.253 nhiễu**, toàn đoạn giữ **96/179** và **14/179**. [Recall](results/full/stage-recall.json) · [Gate](results/full/gate-outcomes.json) · [Hai ablation phụ](results/full/exploratory-summary.json) · [Proxy ID](results/full/identity-proxy-all.json)

## Ca 03 và 04 riêng

| Nhánh | 03 F8–F23 · strict/14 · IoU TB | 04 F4–F20 · strict/15 · IoU TB |
|---|---:|---:|
| A | 0/14 · 0,0987 | 0/15 · 0,0624 |
| B0 | 0/14 · 0,0987 | 0/15 · 0,0624 |
| B1 | 0/14 · 0,0987 | 0/15 · 0,0624 |
| B2 | 1/14 · 0,5690 | 0/15 · 0,0624 |
| B3 | 3/14 · 0,5441 | 3/15 · 0,4883 |
| B4-smooth | 3/14 · 0,5382 | 3/15 · 0,4855 |
| B4-gate / B4-Z | 3/14 · 0,5055 | 3/15 · 0,4620 |

B0 một giả thuyết đạt tổng 6/38 trên ba ca mốc tay và tăng cảnh báo overlap trên tập chung. Toàn bộ mốc tay giữ tách khỏi các cohort. Ca 08 trùng xe 03. Kết quả tài liệu 0,7414 là với nhãn tay rev20. Mã và snapshot đó chưa có. [Chẩn đoán từng ca](CASE_03_04_DIAGNOSIS_VI.md)

## Cùng lượt kiểm và mốc, chi phí chạy

Đúng một lần kiểm và thêm một mốc oracle trên mỗi đoạn, chạy lại Auto cả hai nửa với mốc kề. Mốc mới tính phí và loại khỏi hộp tự đạt. Midpoint so với gợi ý nhập nhằng lần lượt còn **200/226 lỗi** sạch, **425/440** nhiễu sau 179 lượt; stress **159/164** sạch và **389/407** nhiễu sau 113 lượt. Đây là mô phỏng công sức, chưa đo người. 03 chọn F16 hoặc F17 đều **1/13**; 04 cả hai chọn F12, **0/14**.

Tách timing 14 đoạn trên máy M4 Pro. B0 lạnh cache scan Python **7,13 / 40,25 ms**, ấm **0,84 / 22,85 ms** P50/P95. Chạy toàn bộ nhánh mới cùng B0 gồm ledger và chi phí phát lại, lạnh **6,09 / 198,01 ms**, ấm **1,95 / 185,65 ms**. Median chịu nhiều đối chứng skip sớm, không dùng để suy rằng các nhánh mới rẻ hơn B0. Từng pha đọc, sinh, giải, emit lưu riêng. Full inference 37,43 giây, RSS tối đa khoảng 405 MB; scorer 5,96 giây. Cache hệ điều hành giữ nguyên, timing không gồm render hoặc thao tác người dùng. [Timing toàn trình](results/named/timing-cold-warm.json) · [Timing từng pha](results/full/stage-timing.json) · [Review](results/full/review-summary.json)
