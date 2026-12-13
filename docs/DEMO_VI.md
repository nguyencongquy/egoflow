# EgoFlow G05 · Kịch bản trình bày và kiểm thử

## 1. Giới thiệu

Khi xe mang cảm biến chạy qua một chiếc xe đang đỗ, cụm điểm của chiếc xe đó dịch chuyển qua từng lần quét. Người gán nhãn cần phân biệt chuyển động do góc quan sát với chuyển động thực của vật thể. EgoFlow giúp giữ cùng một ID, đặt hộp 3D tại các khung quan trọng và rà soát các khung còn lại. Mục tiêu là giảm thao tác lặp trong khi vẫn giữ yêu cầu chất lượng.

## 2. Phương pháp

Studio dùng thông số hiệu chuẩn cảm biến và tư thế xe thu dữ liệu tại từng thời điểm để quy đổi hộp từ hệ LiDAR sang hệ tọa độ toàn cục. Giữa hai mốc, hệ thống tính vị trí theo thời gian, nội suy hướng quay rồi chuyển hộp về hệ LiDAR của từng khung. Với xe, chế độ tự động có thể dùng đường cong Hermite hoặc nội suy thẳng tùy hình học của hai mốc.

Người gán nhãn kiểm tra tâm, kích thước, hướng xe và ID trên các hình chiếu. Khi vật thể bị che, có thể đối chiếu camera và khung kế cận. Nếu thiếu bằng chứng 3D, cần ghi nhận để kiểm tra thêm. Chỉ đánh dấu ngoài cảnh sau khi đã kiểm tra vùng lân cận và xác định vật thể thực sự vắng theo [quy ước demo](../research/LABELING_GUIDE_VI.md).

## 3. Kết quả

**Nội suy đoạn dài.** Trong [kiểm toán trước V12](../research/Audit_before_V12/AUDIT_VI.md), 71 đoạn có hai mốc tham chiếu cách nhau 16 bước. Trong 1.065 vị trí ở giữa, 1.035 có tham chiếu và 922 có cả hộp dự đoán lẫn tham chiếu. Số hộp đạt tăng từ 357 ở V7 lên 426 ở V11 QC. Chỉ Z39, một xe đứng yên, đạt cả 15 khung. Các bản QC sau V7 có sử dụng đáp án khi rà soát. Đây là kết quả nghiên cứu, chưa thể dùng để công bố độ chính xác tự động của Studio.

**Dự đoán tiến.** [Thử nghiệm F4](../frontend/public/home/paired-f4.json) dùng 84 cửa sổ trên 59 track thuộc 5 cảnh nuScenes mini, trong đó 82 cửa sổ có đối chứng. Khi thêm mốc F2 vào lịch chỉ có F0, sai số tâm trung vị tại F4 giảm từ 20,56 m xuống 1,76 m. Có 79 ca cải thiện, 2 ca kém hơn, 1 ca bằng nhau. Vẫn còn 35 ca lệch ít nhất 2 m. Trong phép thử này F4 là đích dự đoán, còn trong demo nội suy F0–F4 thì F4 là mốc đã biết.

## 4. Giới hạn

Hai mốc chưa cho biết chính xác xe bắt đầu phanh hay rẽ lúc nào. Nhãn tham chiếu theo phần LiDAR nhìn thấy cũng có thể thay đổi tâm khi góc nhìn đổi. Một hộp ôm sát điểm vẫn có thể bám nhầm xe. Trong 70 đoạn chưa đạt, theo nguyên nhân đầu tiên có 16 đoạn thiếu tham chiếu, 16 thiếu đầu ra, 35 trượt hình học và 3 trượt tiêu chí điểm.

Chưa có thử nghiệm người dùng đủ điều kiện để kết luận mức tiết kiệm thời gian so với CVAT. Khi nghiệm thu, cần kiểm tra độ phủ theo từng ID vì quy trình xuất hiện vẫn có thể cho qua đoạn thiếu hộp. Xem [các giới hạn đã ghi nhận](LIMITATIONS_VI.md).

## 5. Kết luận

EgoFlow có thể tạo các hộp nháp từ hai mốc và cho phép người dùng sửa đoạn sai. Khi trình bày, hãy cho thấy cả một đoạn bám tốt và một khung cần chỉnh. Bước đánh giá tiếp theo là cho người dùng đặt mốc trên dữ liệu mới, ghi thời gian, số mốc bổ sung và số lỗi ID ở cùng tiêu chuẩn đầu ra.

## Thực hành trên bản sao dữ liệu

| Cảnh | Thao tác | Dấu hiệu cần kiểm tra |
|---|---|---|
| `sample-arterial-cruise` | Nhận cảnh, nhấn **N**, kéo từ đuôi tới đầu xe, chỉnh hộp và nhấn **K** ở F0. Chọn F4, chỉnh cùng ID, nhấn **K**. | F1–F3 có hộp nội suy. Nếu bật ngoại suy và đủ điều kiện, F5–F8 là dự đoán sau mốc cuối. |
| `sample-parking-lot` | Chọn `car-slot-01`, kiểm tra và nhấn **K** ở F4 trước, sau đó quay lại F0 và đặt mốc. | F1–F3 được nội suy theo cùng ID dù thao tác ngược thời gian. |
| `sample-urban-intersection` | Chọn `car-turn-02`, xác nhận F0 và F16. Rà F1–F15, thử thêm một mốc ở đoạn xe đổi hướng. | Phân biệt nháp nội suy với mốc đã chốt. Kiểm lại hai phía của mốc mới. |

- **Nhận diện mốc.** Chọn cùng vật thể trên thanh thời gian. ● là mốc đã lưu, ◆ là mốc tham chiếu, ▸ là gợi ý cần kiểm tra. Một ca đã có sẵn hai mốc có thể xem từ cả hai đầu. Nếu khung đích đang trống và hợp lệ, nhấn **K** để mở nháp từ mốc gần nhất, chỉnh rồi nhấn **K** lần nữa để lưu.
- **Phối cảnh LiDAR.** Trong chế độ Chọn, kéo chuột trái để xoay, kéo chuột phải hoặc giữa để dịch và cuộn để thu phóng. Có thể tắt xoay dọc trong cài đặt LiDAR. Nhấp đúp hộp để lấy vật thể làm tâm xoay.
- **Top, Back và Side.** Kéo trong hộp để dịch. Kéo cạnh để đổi một chiều, kéo góc để đổi hai chiều. Mặt đối diện đứng yên. Dùng nút ⇄ để đổi giữa Back và Front. Khi khung không có ảnh RGB, ô trên bên phải hiển thị số đo theo từng chuyển động của chuột.
- **Chỉnh chính xác.** Giữ **Alt** trước khi kéo để giảm độ dịch xuống 1/5. Kéo vòng tròn trên Top hoặc giữ **Shift** và kéo ngang để xoay hộp. Nhấn **Esc** khi đang giữ chuột để hủy lần kéo hiện tại. Nhả chuột để kết thúc chỉnh thử, rồi nhấn **K** để lưu mốc.
- **Xem chi tiết.** Cuộn tại điểm muốn phóng to. Dịch góc nhìn bằng cách kéo vùng trống hoặc kéo chuột phải, chuột giữa. Nhấp đúp để đặt lại. Nút **360°** bật và tắt chế độ xoay góc nhìn của từng ô.
- **Xóa và hoàn tác.** Thử xóa F2 bằng **Delete**, kiểm tra F1 và F3 rồi nhấn **Ctrl+Z**. Xóa mốc F4 và kiểm tra các nháp phụ thuộc đã được thu hồi. Hoàn tác, tải lại trang và đối chiếu số hộp, mốc và ID.

### Phạm vi đã kiểm tra trên máy bàn giao

Đã kiểm tra 48 khung LiDAR qua API và thao tác trên trình duyệt ở ba cảnh mô phỏng bằng SQLite riêng. Đây là kiểm tra chức năng. Ba cảnh không có ảnh RGB thật. Chưa chạy tám ca nuScenes và hai cảnh trống do thiếu dữ liệu cảm biến gốc. Các số liệu nghiên cứu ở trên được đọc từ kết quả đã lưu.

Khi có bộ dữ liệu thật, dùng [hướng dẫn dựng demo](../README.md) với thư mục đầu ra mới. Thử lần lượt các ca xe đứng yên, nội suy dài, vào cua, đổi tốc độ, che khuất, người đi bộ và bổ sung mốc. Với ca 07 dự đoán tiến, chỉ dùng lịch sử tới F19 để dự đoán. Giữ các khung sau F19 riêng cho bước chấm.
