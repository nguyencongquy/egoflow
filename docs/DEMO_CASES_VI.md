# Tám ca QC | Nội dung thẻ demo

[Script dựng demo](../scripts/prepare_research_demo.py) dùng [danh sách vật thể](../research/yaw_qc/roster.json) và [nhãn QC](../research/yaw_qc/labels.json). Trang Benchmark LiDAR đối chiếu cảnh, mã vật thể và hai đầu khoảng trong [demo-cases.json](../dashboard-data/demo-cases.json) với bộ QC đang mở. Nếu đang dùng bộ demo cũ, hãy [dựng bộ mới ở thư mục riêng](../README.md#dựng-8-cảnh-nghiên-cứu-và-2-cảnh-trống).

| ID | Vật thể | Scene | Khoảng | Nội suy đạt / chấm được ở cả V6 và V7 | Lưu ý |
|---|---|---|---|---|---|
| 01 | Xe tải | 0916 | F12–19 | 6/6 | Phân biệt chuyển động ego và vật thể |
| 02 | Bus NUS | 0916 | F20–23 | 2/2 | Xe buýt thân liền, kiểm hai đầu và đáy |
| 03 | SUV vào cua | 0103 | F10–19 | 8/8 | Kiểm tâm và hướng trên đoạn cong |
| 04 | Xe đổi tốc | 0553 | F21–29 | 5/5 | F23, F24 thiếu tham chiếu hợp lệ trong 7 khung giữa |
| 05 | Che khuất | 0916 | F0–13 | 5/5 | Chấm riêng F0–2 và F8–13. Outside F4–5 |
| 06 | Người đi bộ | 1094 | F14–16 | 1/1 | Chỉ một khung giữa |
| 07 | Sedan | 0103 | F19–29 | 9/9 | Phép dự báo riêng dùng F19, F20 và đạt 0/4 tại F21–24 |
| 08 | Toyota | 0757 | F13–29 | 15/15 | Kiểm F14–28 sau khi xác nhận hai đầu |

**51/51 khung chấm được trên 53 vị trí của 9 đoạn tuyển chọn**, với mốc sạch. Đây là tập con của bài nội suy chính. Không dùng tỷ lệ này cho toàn bộ sản phẩm. [Báo cáo pilot](../research/guide_v7/REPORT.md) ghi nhận lượt thử tự động trên Chrome đạt 23/24 hộp nội suy với quy trình khác.

[Phiên V7](../research/guide_v7/launch.py) đặt sẵn mốc đầu. Phiên trống cho người dùng tự vẽ. Các cửa sổ trong JSON là dữ liệu chấm hồi cứu, không đưa mốc đích hoặc nhãn tương lai vào dự báo. Kiểm cụm điểm LiDAR trước khi đặt hộp. RGB hỗ trợ kiểm ID và vật cản theo [quy tắc gán nhãn](../research/LABELING_GUIDE_VI.md).
