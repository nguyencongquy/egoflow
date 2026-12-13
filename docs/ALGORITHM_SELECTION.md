# EgoFlow | Chọn thuật toán cho dashboard

Trang [Benchmark LiDAR](../frontend/src/dashboard/main.tsx) hiển thị [kết quả pilot](../dashboard-data) đã lưu trên nuScenes mini. [Studio với gói lidar](STUDIO_QC_VI.md) dùng V7 cho nội suy Auto và căn hộp, V6 cho dự báo và bám scan trong bộ demo QC. Chế độ mẫu giữ thuật toán nền. Xem [8 ca QC](DEMO_CASES_VI.md) và [cách chấm](BENCHMARK_METHODOLOGY.md).

## Nội dung đề xuất cho trang tổng quan

**V7 tăng số hộp nội suy đạt chuẩn từ 429 lên 460 trên 1.117 vị trí chấm được.** Trong đó 42 hộp chuyển từ trượt sang đạt, 11 hộp chuyển từ đạt sang trượt. Cả hai bản có 15/163 đoạn đạt toàn bộ. Người gán nhãn vẫn cần kiểm tra từng đoạn.

| Chức năng trong pilot | Mã nguồn | Lý do chọn và giới hạn |
|---|---|---|
| Fit tại mốc | [V7](../research/guide_v7/v7.py) | Giữ 1.595/1.595 mốc sạch trong phép thử. Với mốc nhiễu mô phỏng, tăng từ 179 lên 199/1.595. Lệch ngang 2 m vẫn đạt 0/1.595. Cho người dùng xem trước và chọn lại cụm khi cần. |
| Nội suy giữa hai mốc | [V7 và phép thử tách thành phần](../research/guide_v7/bench.py) | Bài chính đạt 429 → 446 → 460 hộp khi lần lượt dùng V6, thêm lọc nền, rồi dùng đầy đủ V7. Bài dài đạt 321 → 338 → 357. Bước cuối gộp cả tách cụm và fit biên. |
| Dự báo chưa có scan mới | [V6](../research/guide_v7/v6.py) | Hai mốc lịch sử, dự báo dịch chuyển. Cả hai bản đạt 16/719 vị trí. |
| Bám thêm một khung đã có scan | [V6](../research/guide_v7/v6.py) | Giữ V6 với 67/185 hộp đạt. V7 thử đạt 66/185. Chỉ đề xuất nháp khi đủ căn cứ. |
| Gợi ý mốc tiếp theo | [Mặc định](../research/guide_v7/policy.py) và [kiểm tra ngược](../research/guide_v7/proposal.py) | Gợi ý nơi cần xem khi có scan. Người gán xác nhận mốc. Chưa chứng minh khoảng tối ưu. |
| Rà đoạn đã có hai mốc | [Review V7](../research/guide_v7/review.py) | Chỉ gợi ý khung cần xem lại. Không tự thêm mốc. |

[Bridge của pilot](../research/guide_v7/bridge.py) thể hiện lựa chọn thực tế. Hai cột benchmark luôn so V6 và V7 thử, kể cả khi pilot giữ V6.

## Đặt riêng trong mục nghiên cứu

[Kiểm toán 16 bước](../research/Audit_before_V12/AUDIT_VI.md) ghi nhận 1/71 đoạn đủ hai đầu đạt cả 15 khung giữa. Có 55 đoạn đủ tham chiếu ở mọi khung. Kết quả V8–V11 có đối chiếu đáp án, cần biểu đồ riêng ghi rõ “Sau QC”. [V11](../research/V11/REPORT_VI.md) đạt 426/1.035 sau QC. Áp dụng ứng viên hạng đầu cho toàn bộ phép thử xe làm hỏng 20 hộp vốn đúng.

Chưa có thử nghiệm người dùng đối chứng đủ điều kiện kết luận mức tiết kiệm thời gian, thao tác hoặc số mốc so với CVAT. Hiển thị “Chưa đo” khi dữ liệu là null.
