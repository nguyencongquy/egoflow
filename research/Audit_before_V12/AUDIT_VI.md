# EgoFlow · Kiểm toán trước V12

**Tái lập 1/71.** Đây là điểm của bản sao QC tích lũy, gồm các sửa đổi dùng tham chiếu. Không phải phép đo độc lập của V11 tự động hoặc người dùng vẽ hai mốc. Không sửa thuật toán, nhãn hoặc Studio.

## 1. Mẫu số và nguyên nhân trượt

183 track riêng biệt. Theo guide_v7/bench.py, chỉ các nhóm X và Z có đủ chuỗi nhãn gốc từ mốc bắt đầu tới bước 16 được xét cho L. Tám demo nhóm 0 không tham gia. windows.csv có 122 cửa sổ L, loại 51 vì ít nhất một mốc không tạo được hộp tham chiếu theo điểm. Còn 71 cửa sổ, 8 log mini, 15 vị trí giữa mốc mỗi cửa sổ. Mỗi đoạn chỉ cần một khung trượt là mất điểm cả đoạn.

Phân nhóm theo điều kiện đầu tiên bị thiếu, không đếm lặp. Đoạn có thể đồng thời mang nhiều lỗi. Dịch chuyển là khoảng cách XY toàn cục tối đa so với vị trí nhãn gốc đầu tiên. Ngưỡng 0,5 m chỉ để phân tích.

| Điều kiện | ≤0,5 m | >0,5 m | Tổng |
|---|---:|---:|---:|
| Ít nhất một khung thiếu tham chiếu | 4 | 12 | 16 |
| Đủ tham chiếu nhưng thiếu hộp | 3 | 13 | 16 |
| Đủ cặp nhưng trượt hình học | 28 | 7 | 35 |
| Hình học đạt hết nhưng trượt điểm | 3 | 0 | 3 |
| Đạt đủ | 1 | 0 | 1 |

Trong 32 đoạn dịch chuyển trên 0,5 m có 14 người đi bộ, 18 xe. Chỉ 7 đoạn có đủ cặp và cả 7 đều trượt hình học. Z39 là ô tô có tâm nhãn gốc đứng yên. Không dùng kết quả Z39 để chứng minh bám xe di chuyển.

Trong 1.065 vị trí, 30 thiếu tham chiếu gồm 21 thiếu 6 điểm, 9 thiếu độ trải 8 cm. Có 16/30 vẫn phát hộp, phải kiểm lại trước sử dụng. Trong 1.035 vị trí chấm được, 113 thiếu đầu ra. Trạng thái cuối ghi 37 extent, 32 distance, 31 cluster, 13 sparse. 922 cặp có cả hai hộp gồm 426 đạt, 248 trượt cả hai nhóm, 74 chỉ trượt hình học, 174 chỉ trượt điểm. Dù bỏ vị trí thiếu tham chiếu, số đoạn đạt trên mọi khung có tham chiếu vẫn là 1.

## 2. Chấm lại và thử độ nhạy

V7–V11 dùng sai tâm XYZ ≤30 cm, yaw ≤5°, IoU 3D ≥0,70 với xe và ≥0,50 với người đi bộ. Số điểm chung phải đạt 90% tập lớn hơn, khe hở lớn nhất giữa điểm chung và sáu mặt hộp dự đoán ≤10 cm. Mọi điều kiện đồng thời. Hàm strict trong helpers/geometry.py khác với cờ C10 chung và IoU 0,95 của bộ chấm trong studio/n1_02b/independent_scorer.py. Proposal v0.6, trang 12–13, yêu cầu khóa ngưỡng trước benchmark và so thao tác ở chất lượng tương đương, không quy định phải đạt 15/15 ở khoảng cách 16 bước.

| Phép thử trên cùng đầu ra QC | Hộp đạt | Đoạn trọn vẹn |
|---|---:|---:|
| Đủ mọi điều kiện | 426 | 1 |
| Chỉ hình học theo lớp | 600 | 4 |
| C10 chung | 571 | 4 |
| Chỉ IoU ≥0,95 | 158 | 0 |
| Giữ hình học, đổi điểm thành 80% và 20 cm | 514 | 2 |

Ép tính IoU đầy đủ 3D trên 922 cặp không làm đổi quyết định nào. 1.035/1.035 hộp tham chiếu tự so đều đạt. Đây là kiểm tra tính nhất quán, không khẳng định nhãn đúng. 922/922 hộp dự đoán khít điểm của chính nó trong 10 cm nhưng 277 trượt mặt khi đo bằng điểm chung. Bỏ riêng điều kiện mặt đưa số đoạn lên 4, bỏ riêng từng điều kiện còn lại vẫn 1. Không nới chuẩn để báo tăng.

## 3. Tham chiếu đang đo điều gì

Nhãn nghiên cứu cắt các điểm trong hộp gốc nuScenes, bỏ 10 cm dưới đáy, lấy cực trị các trục, giữ góc nhãn gốc. Đây là hình bao phần quan sát được. [Schema nuScenes](https://github.com/nutonomy/nuscenes-devkit/blob/master/docs/schema_nuscenes.md) tách số điểm trong hộp khỏi mức thấy trên sáu ảnh. Đếm điểm trong hộp chưa chứng minh từng điểm thuộc đúng ID. Thiếu điểm không đủ kết luận Outside.

- 395/1.035 tâm tham chiếu phần nhìn thấy lệch tâm hộp gốc trên 30 cm. IoU trung vị giữa hai định nghĩa là 0,447. 142 hộp có ít nhất một chiều dưới 30 cm. 213 có dưới 20 điểm sau lọc.
- 166 khung có một điểm cực trị mà nếu bỏ riêng điểm ấy, tâm theo ít nhất một trục có thể dịch trên 30 cm. Đổi ngưỡng bỏ đáy từ 10 xuống 5 cm làm 84 quyết định đổi chiều, 38 tăng và 46 giảm. Tăng lên 15 cm làm 52 thay đổi, 13 tăng và 39 giảm. Mẫu cố định, không đổi lại mốc hay dự đoán. Hộp thay thế không lập được tính trượt trong phép thử độ nhạy.
- 39/922 khung có điểm trong hộp tham chiếu đồng thời nằm trong hộp khác. 132/848 khung ước lượng được nền có điểm tham chiếu bị bộ lọc đánh dấu thấp. Đây là cờ kiểm tra, không phải bằng chứng gán sai. Chưa xác minh ID thủ công và chưa có mask từng điểm độc lập.
- Đối chứng Auto với mốc hộp gốc và đích hộp gốc đạt hình học 24/71, gồm 22 gần tĩnh, 2 dịch chuyển trên 0,5 m. Auto với mốc và đích theo điểm đạt hình học 3/71. Hai thử nghiệm đổi cả đầu vào và đích, không so trực tiếp với 1/71 và không kết luận tăng độ chính xác. Không dùng hộp vật lý thay quy tắc LiDAR của demo.

## 4. Kiến trúc và lỗi định vị được

Phát lại Auto, policy.between, v6.measured và v7.refine, khớp toàn bộ cờ V7. Auto 64 hộp đạt và 2 đoạn. Fit đầu cứu 298, phá 45, còn 317 hộp và 1 đoạn. V6 cứu 20, phá 16. V7 cứu 41, phá 5. Các bản sao QC V7 → V8 → V9 → V10 → V11 tăng từ 357 → 369 → 398 → 417 → 426. 68/69 hộp tăng nằm ở đoạn V7 chỉ đạt tối đa 9/15. Không hộp tăng nào ở đoạn từng đạt từ 13/15. Không có nghịch lý giữa tăng số hộp và đứng yên ở số đoạn.

| Đoạn | Auto | Fit đầu | V6 | V7 | V11 QC | Phát hiện |
|---|---:|---:|---:|---:|---:|---|
| Z30 | 15 | 0 | 0 | 0 | 0 | scene-0553, trung vị điểm dư 0 → 295 ở Fit, còn 78 sau V7. F8 có 202 điểm giao xe tải và trailer. Kiểm lại vùng nối trước khi nhận làm chuẩn. |
| Z116 | 14 | 0 | 0 | 0 | 0 | scene-1100, khe hở trung vị từ 3,5 lên 19,2 cm. Cả 15 trượt mặt theo chiều rộng. |
| X2 | 1 | 11 | 14 | 14 | 14 | scene-0061, F22 trượt duy nhất khe 24,4 cm dù chung 99,3% và IoU 0,898. Có phương án đạt trong cả kho V10 và V11. |
| Z39 | 15 | 15 | 15 | 15 | 15 | Đối chứng đứng yên phải bảo vệ. |

V11 tạo obs từ các hộp đã phát trước đó và hai mốc. make11.py chỉ lặp qua khung đã có trong obs, không tạo lại khung bị bỏ trống. Voxel tích lũy phục vụ xem, phần sinh hộp dùng cây điểm theo khung đã căn chỉnh. Không có bảo đảm nhận lại đúng ID sau gián đoạn. Người đi bộ không chạy nhánh xe V10/V11. V11 bổ sung sau so với bản sao QC, không phải một lần chạy độc lập.

Chọn hậu nghiệm tốt nhất từng khung từ Auto, Fit, V6, V7, bản sao V11 QC và tập ứng viên đã lưu V10/V11 cho 619 hộp và 6 đoạn đạt. Cả 6 đều gần tĩnh. Đây là trần của tập đã xét, không phải trần thuật toán, không bao gồm mọi biến thể từng chạy. Xếp hạng tốt hơn một mình chưa đủ.

## 5. Quyết định trước khi làm V12

1. Đóng băng benchmark lịch sử. Ghi riêng khung có thể gán, khung thiếu chứng cứ, lỗi thiếu đầu ra và thất bại hình học. Không hồi tố xóa ca khó. Ghi rõ số đoạn đủ điều kiện trên tổng đầu vào.
2. Duyệt LiDAR độc lập Z30 F8 và vùng nối, Z116 hai mặt bên, X2 F22 và nhóm nhạy với cắt đáy. Lưu ID điểm, lý do bỏ nền, mức quan sát hai đầu và cờ không đủ căn cứ. Chỉ dùng camera kiểm ID, không dựng chiều sâu.
3. Trước khi thêm mô hình, giữ Auto như một phương án cạnh tranh xuyên suốt. Kiểm thử hồi quy Z30, Z116, Z39 và X2, giữ nguyên hộp người dùng xác nhận. Tách riêng khôi phục quan sát bị mất và bám ID cho xe chuyển động. Không ép điền nơi không có bằng chứng.
4. Đánh giá trên log chưa dùng phát triển với hai mốc người thật. Báo đủ đoạn, số mốc thêm, lượt sửa và thời gian đến cùng chuẩn. Không tuyên bố tiết kiệm so với CVAT từ phép kiểm toán này.

## Tái lập

Mở AUDIT.html. Các cột C, Y, I, P, F trong pattern lần lượt báo trượt tâm, yaw, IoU, tỷ lệ điểm chung, mặt hộp. stages.csv là dữ liệu từng bước. Chạy bash ../Audit_before_V12/replay.sh từ guide_v7 trên bản sao đủ dữ liệu, phụ thuộc và các bản V8–V11. Mã chỉ ghi vào thư mục kiểm toán. ZIP không chứa bộ dữ liệu gốc.
