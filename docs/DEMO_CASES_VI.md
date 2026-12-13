# Hai bộ demo trong Studio

## Tám ca QC

[Script dựng demo](../scripts/prepare_research_demo.py) dùng [danh sách vật thể](../research/yaw_qc/roster.json) và [nhãn QC](../research/yaw_qc/labels.json). Trang Benchmark LiDAR đối chiếu cảnh, mã vật thể và hai đầu khoảng trong [demo-cases.json](../dashboard-data/demo-cases.json) với bộ QC đang mở. Nếu đang dùng bộ demo cũ, hãy [dựng bộ mới ở thư mục riêng](../README.md#chạy-qc-và-legacy-bằng-một-lệnh).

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

## Tám ca Legacy

Các ca này dùng nhãn nuScenes gốc. Cùng số thứ tự ở hai bộ có thể chỉ các vật thể và khoảng thời gian khác nhau. Mỗi ca có mã cảnh riêng để tách phần chỉnh sửa.

| Ca | Tình huống | Scene | Mốc có sẵn | Mốc bổ sung khi so sánh |
|---|---|---|---|---|
| 01 | Xe tải gần đứng yên, ego di chuyển | 0916 | F12, F33 | — |
| 02 | Xe trôi chậm, khoảng nội suy dài | 0916 | F8, F31 | — |
| 03 | Xe vào cua | 0103 | F8, F23 | F7, F24 |
| 04 | Xe đổi tốc độ | 0103 | F4, F20 | F3, F21 |
| 05 | Che khuất rồi có điểm trở lại | 0916 | F0, F13 | — |
| 06 | Người đi bộ đổi hướng | 0103 | F5, F15 | — |
| 07 | Dự báo F20–F29 với lịch sử đến F19 | 0103 | F15, F17, F19 | — |
| 08 | Thêm mốc để sửa đoạn vào cua | 0103 | F9, F22 | Người dùng đặt mốc bằng K |

Ở **Đánh giá thuật toán**, ca 03 và 04 mặc định dùng **Dynamic Multi-Anchor**. Với nguồn **Mốc tham chiếu**, có thể thêm hai mốc ngoài đoạn cho Dynamic, C07 Kinematic hoặc C09 GBDT nhiều mốc. Phạm vi chấm giữ nguyên. Chọn **Mốc đang lưu** để kiểm tra riêng các mốc trong workspace, kể cả mốc đã chỉnh ở ca 08.
