# EgoFlow G05 · Nội suy dài nhất và chọn keyframe theo vật thể

**Quyết định** — Giữ 58942. B1 thua lịch đều chọn trên development. B2 chưa giảm rõ việc sửa tại cùng ngân sách. B3 có tín hiệu đáng nghiên cứu để xếp hàng kiểm tra.

## Dữ liệu và giao thức

A là source P0 đang phục vụ 58942, PID 90925. Snapshot SQLite đọc riêng ở revision 33, scene tay gốc để Linear. Nghiên cứu khóa Auto trên bản sao khi so lịch mốc. 10 scene mini có **404/404 LiDAR keyframe và 8 log**. B1 có **687 đoạn liên tục, 14.672 hộp tham chiếu** cho mỗi điều kiện sạch/nhiễu. Oracle quét **389.464 cặp** gồm cặp liền và hai điều kiện. B2/B3 có 644 đoạn mô phỏng và 4 ca riêng. Mỗi đoạn ngắt tại lỗ nhãn. Policy nhận clock toàn cảnh; biên vòng đời chỉ được mở khi người vận hành mô phỏng chốt. Không tính cặp mốc liền nhau thành nội suy thành công.

Strict là tâm XYZ ≤0,30 m, yaw cung ngắn ≤5°, IoU 3D ≥0,70 cho xe và ≥0,50 cho pedestrian/bike theo EgoProp. Nhánh phụ là min IoU ≥0,95, tách khỏi xác suất dự báo. Chỉ số chính là hộp tự sinh đạt / toàn bộ hộp cần gán, kể cả mốc. Ngưỡng được khóa trước B. Đề án yêu cầu cùng chuẩn nghiệm thu và độ đầy đủ; mong muốn nội suy dài nhất không được dùng để gán ngưỡng định lượng cho mentor. [Protocol](protocol.md) · [Kiểm kê](results/inventory.json) · [Ma trận đề án](TRACEABILITY_VI.md)

### Đối chiếu EgoProp

Tái triển khai C-linear lịch sử theo timestamp LiDAR gần nhất, thêm đầu/cuối, giữ kích thước mốc đầu và yaw-only. Đúng 5 scene 0655/0796/0103/0061/0553, **201 sample, 598 track theo scene, 11.869 hộp**. Đo khớp **7.553/11.869** ở 2 s và **7.701/11.869** ở 4 s, giữ 3.619 và 2.247 mốc. C trong source ZIP mới dùng PCHIP/template; số lịch sử chỉ dùng cho C-linear. Chấm lại prediction C đã lưu của track41 và tái tính độc lập đều đạt **30/30**, IoU **0,966003**. OpenScene và số T15 trong tài liệu để riêng. [Năm scene](results/egoprop-five-scenes.csv) · [Track41 và SHA phiên bản](results/egoprop-track41.json) · [Giao thức nội bộ EgoProp](inputs/nuscenes_verification.md)

### Lời khuyên hiện hành

Service đọc mốc có từ trước đến frame hiện tại, support ở mốc cuối, sensor ở frame kế tiếp và cắt theo khoảng vắng. F0 bus-001 trả insufficient_evidence; từ F0/F10 tay đề nghị **F11**, +0,500441 s do đổi hướng/kích thước. Seed hai mốc nghiên cứu thiếu lineage hợp lệ bị từ chối. Fixture xác nhận ba giới hạn **0,65/1,5/4 s**. Đây là ngân sách nhảy kiểm tra. Sau hai mốc, bộ ước lượng cửa sổ dùng bảng mini cho min IoU ≥0,95; ranker phân bổ lượt review. Oracle farthest pair nằm ở đường offline. Proxy 58942 mô phỏng luật, giữ riêng với service thực. Auto gọi motion adapters theo class, clock và fallback. [Service](results/service-audit.json) · [Method và fallback](results/B4-limited.json)

## B1 · Trước mốc phải

Oracle sạch từ **cùng điểm đầu** có P10/trung vị/P90 **2 / 7 / 21,4 bước** và **1,00 / 3,50 / 10,65 s**. Tối đa 40 bước. 53 đoạn từ đầu không có cặp nội suy đạt. Cặp xa nhất ở vị trí bất kỳ có trung vị 11 bước; chuẩn min IoU 0,95 từ đầu có trung vị 2 bước. Nhóm tĩnh ≤0,5 m có trung vị 13 bước (171 đoạn), nhóm còn lại 6 bước (516 đoạn). **211/687 đoạn** có điểm bắt đầu mà cặp dài đạt sau một cặp ngắn trượt. DP chỉ dùng cạnh độc lập hai mốc Auto. [Oracle từng track](results/oracle-tracks.csv) · [Đường cong gap](results/gap-curve.csv)

| Lịch sạch | Mốc | Hộp tự sinh đạt / 14.672 | Hộp cần sửa | Cạnh có interior đạt | Mốc sau bổ sung tối ưu offline |
|---|---:|---:|---:|---:|---:|
| Lịch đều chọn trên development | 3.824 | 8.846 · 60,29% | 2.002 | 77,81% | 4.747 |
| 58942 proxy | 11.765 | 2.876 · 19,60% | 31 | 98,54% | 11.792 |
| Tốc độ/yaw | 4.497 | 9.168 · 62,49% | 1.007 | 81,05% | 5.121 |
| B logistic 10% | 5.413 | 8.027 · 54,71% | 1.232 | 84,05% | 6.010 |
| B bảng tần suất 10% | 6.567 | 7.720 · 52,62% | 385 | 93,48% | 6.812 |
| Oracle strict | 3.014 | 11.658 · 79,46% | 0 | 100% | 3.014 |

B logistic 10% giảm **5,58 điểm %**, CI theo log **[−14,57; +1,95]**, thêm 1.589 mốc; dưới cùng chuẩn và độ đầy đủ, oracle bổ sung cần hơn đối chứng 1.263 mốc. Bỏ từng log thì delta vẫn âm (−7,87 đến −3,38 điểm %). Trong 2.522 cạnh thực chọn đủ bằng chứng, rủi ro ước lượng 7,14%, lỗi thực **16,26%** vượt trần 12%. Bảng tần suất cho lỗi thực 6,67% trên 3.266 cạnh nhưng tốn nhiều mốc. B 10% có 1.899 lượt rút ngắn do thiếu hỗ trợ, 305 lượt gợi ý quá điểm kết thúc chưa biết, 180 đoạn đầu đề nghị xa hơn oracle; bỏ lỡ trung bình 6,02 bước khi chọn ngắn hơn. Trung vị mốc thứ hai là 4 bước/2,00 s. Coverage 100% trong envelope sau khi mô phỏng chốt mốc cuối; số đó không đo khả năng nhận ra vật thể đã biến mất.

Mốc nhiễu làm lịch đều còn **20,92%**, B còn **17,23%**. Lỗi đoạn thực chọn B lên **79,39%**, dù dự báo 7,08%. B mức 20% đạt 58,22% trên mốc sạch và tốn 4.117 mốc. Hai hàm mục tiêu xa nhất/cost trùng lựa chọn ở mức 10% trong lượt này. Xem bảng đầy đủ cho gap, giây, từ chối, mất cơ hội, 0,95 và CI. [Policy theo lịch](results/rollout-summary.csv) · [Ghép theo track](results/paired-rollout.csv) · [Từng frame](results/rollout-frames-B.csv.gz) · [Ca thua](results/worst-rollout.csv)

Trên giao **7.595 frame** mà cả hai lịch sạch đều giữ làm mục tiêu auto, strict đạt **6.480 A / 6.528 B**. IoU 3D TB **0,8620 / 0,8554**, yaw **0,645° / 0,565°**, sai tâm **0,134 / 0,150 m**, sai đáy tuyệt đối **0,037 / 0,047 m**. Giao này ghi **5 / 2** cờ hộp chồng lên vật thể khác nhiều hơn intended và không có vụ lật >150°. Tính toàn bộ hộp có dự đoán, cờ là **6/10.848 A** và **2/9.259 B**; khác biệt ở tập được chọn, không phải số ID switch. [Giao frame](results/primary-common.csv) · [Từng frame đầy đủ](results/primary-per-frame.csv.gz) · [10 ca thua của B](results/worst-B-ten.csv)

## B2 · Sau hai mốc, cùng thêm một mốc

| Chính sách | Đoạn | Tổng mốc | Hộp tự sinh đạt / 5.633 | Hộp còn lỗi |
|---|---:|---:|---:|---:|
| Midpoint / 58942 gap / ranker | 644 | 1.932 | 3.192 | 509 |
| Giá trị chia đoạn B | 644 | 1.932 | 3.197 | 504 |
| Bất đồng chuyển động lớn nhất | 644 | 1.932 | 2.932 | 769 |
| Kết hợp motion và LiDAR | 644 | 1.932 | 2.965 | 736 |
| Chỉ ICP | 644 | 1.932 | 2.776 | 925 |

B chia đoạn tăng **5 hộp**, delta **+0,089 điểm %**, CI **[−0,039; +0,220]**, tốt ở 10 đoạn và kém ở 7. Với replay chỉ thêm mốc khi hộp được mở không đạt, lượt 1 tính **644 review**, gồm **397 lượt không sửa** ở cả midpoint, 58942 gap và B. Lỗi còn lại **553 / 553 / 548**. Sau ba lượt, 58942 gap còn 185 với 464 mốc bổ sung, B còn 211 với 456 mốc, midpoint còn 285 với 432 mốc. Mỗi vòng ghi lựa chọn, mở một tham chiếu, chấm lại Auto cả đoạn và không credit mốc như dự đoán. Sai số tay và thời gian định vị chưa đo. [Cùng ngân sách](results/review-summary.csv) · [CI ghép cặp](results/review-paired.csv) · [Review không sửa](results/review-selective.jsonl.gz)

- **0655** — 11 mốc archive đúng F0/4/8/12/17/20/24/28/32/36/40. Tâm dịch tối đa **0,651 m**. F0–F40 đạt **14/39**. B chia đoạn, 58942 và midpoint đều chọn **F20**, đạt **38/38**. Oracle từ F0 đi được đến F25, cặp bất kỳ dài nhất 32 bước và đường đi tối thiểu 3 mốc F0/F9/F40. [Xếp hạng](results/0655-rankings.json)
- **Bus 0916** — Tay Bendy, GT Rigid. Auto F0/F10 **0,5231**, **0/9 strict**. B chia đoạn chọn F5 như midpoint, đạt **3/8**, IoU **0,7901** sau mở thêm một mốc GT. Motion chọn F6, đạt 1/8. Tracking nghiên cứu trước bị ambiguous_surface ở F6 rồi trả hold F0. F10 IoU 0,049 dù confidence 0,895. Confidence là tín hiệu hình học, chưa xác nhận bám đúng. [Xếp hạng](results/bus-rankings.json)
- **Research 03** — Seed F8/F23 catalog đối chiếu nuScenes, Auto **0,0987**, 0/14 strict. B chia đoạn chọn F15; F16/F20/F21 xếp **2/10/12**. Midpoint chọn F16, ba hạng **1/9/11**. Ca 08 trùng instance, không nhân đôi. Số Adaptive thành viên **0,0887→0,7414**, **11/14 IoU ≥0,70** theo nhãn tay revision 20 là số tài liệu. DB trong ZIP ở rev 3; thiếu đúng source/snapshot. [Xếp hạng](results/case-03-rankings.json) · [Kiểm kê ZIP](results/member-exposure-audit.json)
- **Research 04** — Auto tái hiện **0,0624**, 0/15 strict từ F4/F20. Midpoint và B chia đoạn chọn F12. Sau thêm một mốc IoU 0,4138, strict vẫn 0/14. Xác minh sai quỹ đạo; overlap nhầm xe không đủ kết luận ID switch. [Xếp hạng](results/case-04-rankings.json)
- **B4 giới hạn** — Đo C09 2A/MA và WP4 2 Hz trên ca khó với mốc gốc/nhiễu. WP4 đổi một hộp bus, IoU giảm 0,5231→0,5192; 03 tăng 0,0987→0,1009, 04 giữ 0,0624. Adaptive đa giả thuyết và bộ fit/đáy mới chưa chạy. Archive fitting 744 lượt có JS geometry chấp nhận 225, xấu 48. Bản thận trọng 51/1 và 93 hộp đúng là số tài liệu thành viên. Bộ 666 hộp Auto của nghiên cứu trước là tập riêng; B Fit làm xấu 171. [WP4 và C09](results/B4-limited.json) · [Fitting archive](results/member-fitting-archived-summary.csv)

## B3 · Xếp hàng QC

Trong 4.345 hộp nội suy sạch có **1.316 lỗi strict**. Review 20% (**869 lượt**) bắt được **692** bằng motion disagreement, **310** midpoint, **294** ranker 58942 mô phỏng, **179** points, **220** ICP và **331** kết hợp. Motion đạt recall 52,58%, precision 79,63%. Để bắt cùng **790 lỗi** (~60%), motion cần **1.485 lượt**, midpoint 2.317, kết hợp 2.227. Hiệu quả xếp hàng nhìn không chuyển thành hiệu quả đặt mốc ở B2.

ICP báo sparse **3.831/4.345**, single-face 134, ambiguous 112, weak 24, observed 244. Brier theo log **0,2413**, kém hơn prevalence development **0,2291**. Một bin dự báo 4,1% có lỗi thực 38,2%. Giữ trạng thái chỉ gợi ý. Với ngân sách chung 20%, motion bắt 104/118 lỗi trên nhóm tăng tốc và 62/70 trên nhóm phanh; nhóm đông bắt 99/191. Các nhóm có thể chồng nhau và chỉ lấy tham chiếu khi chấm. [Theo tình huống](results/qc-by-situation.csv) · [QC 10/20/40% và cùng recall](results/qc-budget.csv) · [Brier theo log](results/qc-brier-by-log.json) · [Reliability](results/qc-reliability.csv) · [Từng hộp](results/qc-frames.csv)

## Kiểm chứng và giới hạn

- 8 outer fold tách theo log, fit và calibration nội bộ khác log. Mini là hồi cứu. Trainval có 850 scene metadata. Bộ 113 scene chỉ log-disjoint với mini và đã dùng để kiểm chứng trước. Holdout thật **PENDING**. Thông tin C09 ghi train 627 scene/46 log tách mini, nhưng mini đã dùng xem kết quả. Không tải sensor mới. Tái tính 701 xác suất đã chọn bằng số học scalar từ hệ số đóng băng, delta tối đa 6,66×10⁻¹⁶; đã xác minh hữu hạn sau cảnh báo matmul của môi trường. [So xác suất](results/probability-verification.json)
- Scorer Shapely upright độc lập khớp **256 cặp**, sai biệt tối đa **1,11×10⁻¹²**. Ma trận chính chấm oriented 3D quaternion. Thay và bỏ nhãn ẩn giữ nguyên advice trên 14 frame ca 03. Test yaw ±π, no future box, từ chối một mặt và oracle không giả định đơn điệu qua. Tắt module B, **21.984 rollout** trùng A trừ thời gian. Hash 202 file nguồn và UI khớp. Rerun đầy đủ từ thư mục mới lặp lại cả bảy bảng thống kê khi bỏ latency. [Độc lập](results/independent-check.json) · [Parity](logs/B-off.log) · [Khớp bảng rerun](results/rerun-parity.json)
- Apple M4 Pro. Ma trận A ~41 s, RSS đỉnh ~217 MB với 4 worker. B2/B3 ~67 s, RSS ~353 MB. Median P95 theo đoạn B1 ~0,30 ms, chưa dùng scan. B3 P50/P95 crop/ICP **0,88/5,20 ms** gồm đọc qua cache, chưa gồm render. CVAT đủ parity và thời gian thao tác người thật **PENDING**. [Tài nguyên A](logs/A-matrix.log) · [Tài nguyên B](logs/B-review.log) · [Protocol CVAT](CVAT_PROTOCOL_VI.md)
- 89 test Python product, 5 Node, 4 nghiên cứu qua. Chromium trên DB riêng xác nhận UI chỉ vẽ track chọn ở F4 và không hiện hold sau hai mốc ở F12. Đây là sai lệch baseline TR-11/TR-12. [Browser](results/browser-audit.json) · [Ma trận nghiệm thu](TRACEABILITY_VI.md)

## Nguồn ý tưởng

Kuznetsova gợi ý chọn mốc tuần tự theo track và so lịch đều trong video 2D. Qi và Auto4D tách tĩnh/động, hình dạng và quỹ đạo khi có cả đoạn; motion tham chiếu ở đây chỉ dùng để chấm. SOTracker, M²-Track gợi ý dùng registration và quan sát chuyển động; B3 dùng chúng để review thay vì triển khai tracker học sâu. Patchwork++ tham chiếu phân đoạn nền; B3 chỉ bỏ dải sát đáy. T15 nội bộ cung cấp ý tưởng ICP, điểm và motion mismatch. Code nghiên cứu tự viết. [Kuznetsova](https://arxiv.org/abs/2012.12554) · [Qi](https://arxiv.org/abs/2103.05073) · [Auto4D](https://arxiv.org/abs/2101.06586) · [SOTracker](https://arxiv.org/abs/2103.06028) · [M²-Track](https://arxiv.org/abs/2203.01730) · [Patchwork++](https://arxiv.org/abs/2207.11919) · [T15](inputs/t15_confidence.md)

[Bản demo tĩnh](DEMO_VI.html) · [Chạy lại](START_HERE.md) · [Quyết định](DECISION_VI.md)
