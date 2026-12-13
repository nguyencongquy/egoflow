# Quyết định · Giữ Studio 58942

**Chỉ tiếp tục nghiên cứu offline.** Không tích hợp nhánh nào. Đường có nhiều hộp đạt hơn vẫn có thể giảm số đoạn dùng được mà không cần sửa.

| Thay đổi | Quyết định | Lý do |
|---|---|---|
| B1 · Skip-edge trên lưới cũ | Chỉ giữ làm ablation | Gỡ tọa độ giả khỏi objective, cả ca 03/04 vẫn 0 strict. Nhiễu stress thua B0 về đoạn và hộp. |
| B2 · Mở rộng lưới | Chỉ nghiên cứu | Tăng recall ứng viên, ích lợi toàn đoạn nhỏ. Ca 04 bị cổng biên cost. |
| B3 · Kết hợp | Chỉ nghiên cứu | Cứu 3 hộp ở từng ca 03/04, tăng overlap nghi nhầm xe trong nhiễu. |
| B4 · Smooth, gate, Z | Chỉ nghiên cứu | B4 sạch 860/1.253 hộp đạt nhưng 96/179 đoạn, B0 837/1.253 và 97/179. Cùng độ phủ sạch B4 57/82, B0 61/82. Gate và Z chưa có lợi ích. |
| Rival khác biệt chính xác, smoothing chung | Chỉ giữ làm chẩn đoán | Kết quả không đổi về số đoạn đạt trong các cohort chính. |
| Gợi ý kiểm nhập nhằng | Giữ midpoint làm đối chứng thao tác | Cùng lượt và mốc, gợi ý mới để lại nhiều lỗi hơn trong 4 cohort tổng hợp. |

Cổng chính yêu cầu cận dưới CI theo log dương so với cả Auto và B0, bảo vệ các hộp đúng và có log mới. B4 tạo thêm 10 cảnh báo overlap trên stress nhiễu so với 0 ở B0. Chưa xác minh độc lập tuyệt đối ID. Không có holdout chưa phơi nhiễm hoặc thời gian thao tác đo thật. Kết quả 03/04 không thay số từ phiên rev20 của nhóm.

**Một thí nghiệm tiếp theo.** Trên driving log chưa phơi nhiễm, khóa lưới B2 và làm một so sánh ghép cặp skip-edge có chi phí prior được giới hạn so với B0 và Auto. Chọn trước các đoạn có đổi tốc hoặc ít điểm, thêm xe gần tĩnh và xe sát nhau làm đối chứng. Gán mốc hai đầu bằng tay, xác minh ID bằng sáu camera trước khi chấm. Tiêu chí chính là số đoạn đạt đủ strict, kèm số hộp tốt bị phá và số lần phải kiểm. Nếu cả hai cổng không qua, giữ B0 làm đối chứng nghiên cứu.

[Benchmark](BEFORE_AFTER_VI.md) · [Ca 03/04](CASE_03_04_DIAGNOSIS_VI.md) · [Demo offline](DEMO_VI.html)
