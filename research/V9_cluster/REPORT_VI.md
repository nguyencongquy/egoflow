# V9 · Tách cụm LiDAR và sinh cuboid cho 123 lỗi V8

**Chỉ dùng ngoại tuyến. Không tự ghi nhãn.** Đối chứng là bộ nhãn QC V8 đã tra tham chiếu. Tách riêng thử nghiệm tự chọn trên dự đoán gốc để tránh dùng đáp án khi chọn.

## Kết quả ghép cặp

| Thước đo | V8 QC | V9 QC |
|---|---:|---:|
| Có ứng viên đạt trong 123 lỗi đích | 0 | 34 |
| Sửa được sau lọc nền và điểm xe khác | 0 | 29 |
| Đạt trên 188 hộp xe chuyển động | 58 | 87 |
| Phanh | 9/34 | 13/34 |
| Vào cua | 16/49 | 22/49 |
| Đạt trên 1.035 vị trí có tham chiếu | 369 | 398 |
| Đúng cả đoạn | 1/71 | 1/71 |

Nhóm phanh và cua giao nhau. 29 thay đổi gồm 22 ngoài hai nhóm, 1 phanh riêng, 3 cua riêng, 3 vừa phanh vừa cua. Riêng trên 29 hộp được chọn, trung vị lỗi tâm 0,525 → 0,041 m, yaw 0,861 → 0,671 độ và IoU 0,480 → 0,913. Không ngoại suy sang 188 hộp. Đọc lại bản sao 938 hộp, so khóa và từng trường hình học với bản V8, chấm 1.065 vị trí ở 71 đoạn. Đúng 29 thay đổi, 369 hộp đạt giữ nguyên. Không điền khung trống. Còn 89 thiếu phương án đạt, 5 bị chặn ở kiểm tra nền hoặc xe khác và 7 giữ từ V8, tổng 101.

## Thử nghiệm sinh và chọn

- Giữ nguyên hai mốc và dự đoán gốc V7. Dùng scan tại thời điểm cần fit trong bán kính 15 m từ hộp cũ. Ba vùng tìm kiếm dựa trên hộp cũ, nội suy theo thời gian và tâm từ khung kề. Không dùng RGB. Vùng lân cận và mốc có thể sai hoặc chỉ thấy một phần xe.
- Ước lượng nền ngoài dấu chân hộp bằng V7. Nối điểm theo khoảng cách 3D có giảm trọng số chiều cao, nới theo khoảng cách tới ego và giới hạn bước nhảy độ sâu. Thử hai mức liên kết và ba mức lọc nền. Giữ hai cụm ưu tiên cùng phương án ghép các cụm có điểm chung với hộp cũ. Nhánh đồ thị riêng đạt 14/123, 11 qua lọc tham chiếu.
- Bổ sung nhánh nối mảng rời bằng khoảng cách tới điểm trong hộp, giới hạn vùng theo kích thước quan sát và thử ngưỡng cao độ từ hai mốc. Nội suy quaternion bằng SLERP hoặc giữ hướng cũ. Kích thước lấy từ cực trị điểm hiện tại, đệm mỗi mặt 4 mm. Kết hợp đạt 34/123. Số ứng viên tăng nên chưa tách riêng hiệu quả SLERP với lợi ích từ ngân sách lớn hơn.
- 4.811 ứng viên trên 188 vị trí được chấm bằng mô hình V8 đã loại log tương ứng khi huấn luyện. Trên 123 lỗi, top 1 đạt 14. Cổng cũ không chọn hộp nào trong 123. Cổng gợi ý thăm dò lọc điểm cũ ≤ 0,15, tăng ≥ 0,20, không có điểm bị gắn nền, xoay dưới 5 độ, dịch dưới 1,5 m. Trong 123, chỉ 2/5 đề xuất đạt. Trên toàn bộ 188 từ V7 gốc, 3/6 đạt, một đã được V8 QC sửa. Không ghi đề xuất. Nếu cứ chọn điểm cao hơn trên 188 từ V7 gốc thì cứu 20 nhưng phá 13 hộp vốn đúng. Loại cách này.
- Bản sao QC chỉ sửa trong danh sách 123. Tra tham chiếu để thử lần lượt ứng viên đạt. Loại khi không ước lượng được nền, có điểm cách nền ≤ 8 cm hoặc lẫn điểm trong hộp tham chiếu khác gần đó. Đây là kết quả có trợ giúp từ đáp án. Không phải tỷ lệ tự động đạt trên xe chưa thấy.

## Chuẩn và giới hạn

Giữ bộ chấm V7 cho xe gồm lỗi tâm XYZ ≤ 0,30 m, yaw ≤ 5 độ, IoU 3D ≥ 0,70, giao điểm chiếm ≥ 90% mỗi tập và hở tối đa 10 cm từ điểm chung tới sáu mặt. Tham chiếu dựa trên điểm trong hộp nuScenes bỏ 10 cm đáy, tối thiểu 6 điểm và độ trải mỗi trục ≥ 8 cm, giữ góc nhãn. Không phải phân đoạn thủ công từng điểm. Chưa xác minh tay ID xuyên chuỗi. Mini đã dùng để phát triển. Đánh giá hồi cứu, chưa có log độc lập. Không dùng bản sao làm đầu vào huấn luyện rồi chấm lại trên chính các đoạn này.

## Nguồn và cách áp dụng

- [Bogoslavskyi & Stachniss, IROS 2016](https://doi.org/10.1109/IROS.2016.7759050) và [depth_clustering](https://github.com/PRBonn/depth_clustering) gợi ý tách nền, ngắt kết nối qua biên độ sâu. V9 dùng đồ thị 3D thay cho ảnh khoảng cách.
- [Model-free Vehicle Tracking and State Estimation](https://arxiv.org/abs/2103.06028) và [LiDAR_SOT](https://github.com/tusen-ai/LiDAR_SOT) gợi ý kết hợp hình dạng và chuyển động. V9 chỉ dùng vùng tìm kiếm theo thời gian và hình học hai mốc, không chạy SOTracker hoặc benchmark Waymo.
- Dùng trực tiếp SciPy [connected_components](https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.csgraph.connected_components.html), cKDTree và [Slerp](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.transform.Slerp.html).

## Kiểm tra và tái lập

Mở REVIEW.html để xem ba mặt chiếu, bật tham chiếu và so hộp cam V8 với xanh V9. qc188.csv là bảng ghép cặp, remaining.csv ghi 101 hộp còn sai. patch.json chứa hình học trước và sau. offline_long.json chỉ dành cho đối chiếu, không nhập trực tiếp Studio. ab.csv và suggestions.csv kiểm tra nhánh tự động. graph_only.csv là phép thử trước khi thêm nhánh bridge.

Đặt V9_cluster cạnh guide_v7 và V8_quality trong dự án gốc. Cần dữ liệu nuScenes, môi trường env.sh, mã V7, dự đoán và mô hình V8 tin cậy. ZIP không đóng gói dữ liệu gốc hay môi trường. Từ guide_v7 chạy trên bản sao vì lệnh tạo lại kết quả.

```sh
bash ../V9_cluster/replay.sh
```

Để tái lập nhánh đồ thị riêng trên bản sao khác, dừng generate trước đoạn Fragments can be disconnected, chạy lại và so ab.csv với graph_only.csv. Không đổi ngưỡng đánh giá. Kiểm tra validate.log và trạng thái 58942 trong before.txt, after.txt.
