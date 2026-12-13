# Quyết định tích hợp

**Giữ Studio 58942. Chưa có module đủ điều kiện pilot.** Cổng rủi ro 10% thất bại trên cả mốc sạch và nhiễu. Adaptive có lợi trên nhóm xe con mini, song từ chối sửa cả ca 03 và 04. Studio còn nguyên.

| Module | Quyết định | Bằng chứng |
|---|---|---|
| Kiểm mốc và xem trước dịch | Chỉ nghiên cứu | 55/238 cảnh báo trên mốc sạch, bỏ sót 139/185 mốc nhiễu và 58/66 lỗi lẫn xe. |
| Khoảng Logistic hoặc Hybrid | Loại khỏi tích hợp | Logistic vượt ngân sách rủi ro. Hybrid 8.216/14.672 thấp hơn 9.163 và 9.168 của sáu bước và tốc độ/yaw. |
| Review hai tầng | Chỉ nghiên cứu | Tuần tự thua midpoint sau ba lượt. Batch hơn 3 lỗi ở 311 mốc sạch và thua 38 lỗi ở 711 mốc nhiễu. |
| Adaptive một giả thuyết | Loại khỏi tích hợp | Làm hỏng 87 hộp đang đạt trong 1.253 hộp nhiễu, overlap nghi nhầm xe tăng mạnh. |
| Adaptive đa giả thuyết | Chỉ nghiên cứu offline | 795 → 837/1.253 sạch, 302 → 333/1.253 nhiễu. Một strict harm trên sạch, thiếu log độc lập và xác minh ID. Ca 04 giữ nguyên 0/15. |
| TR-11/TR-12 | Đề xuất để review | Lỗi baseline tái hiện trên bản sao. Chưa áp patch Studio. |

**Thí nghiệm tiếp theo.** Khoá luật hiện tại và thử nghiệm đối trọng có đo giờ trên driving log chưa phơi nhiễm. Thu mốc thật khi đặt mốc thứ hai, có xe gần tĩnh, rẽ, lẫn xe và đổi tốc. So EgoFlow nguyên bản với hỗ trợ offline có quyền từ chối. Giữ midpoint, sáu bước và tốc độ/yaw làm đối chứng định trước. Chấm mù completeness, ID và strict theo log, rồi so thời gian tới cùng mức nghiệm thu. [Protocol](CVAT_PROTOCOL_VI.md)

[Benchmark](BENCHMARK_VI.md) · [Demo](DEMO_VI.html) · [TR-11/TR-12](TR11_TR12_DIAGNOSIS.md)
