# Quyết định · Giữ cấu hình 58942

| Module | Quyết định | Bằng chứng |
|---|---|---|
| Chọn nội suy | Giữ Auto, giữ C09 trong so sánh offline | C09 giúp ca bus. Bộ chọn theo mốc chỉ tăng +0,00055 IoU trên mini, cần validation ngoài mini. |
| Kích thước | Giữ hiện tại | Đồng thuận mốc không đổi IoU trên tập GT; nhánh quan sát LiDAR giảm 0,0025. Bendy luôn giữ giá trị nhập. |
| Tracking một mốc | Giữ hold, loại B khỏi tích hợp | Bus-001 bám từ F1 đến F5 ở IoU ≥0,5, sau đó trôi theo chiều thân xe. F10 vẫn sai 9,66 m và IoU 0,049. Mini giảm 0,0468 IoU và 159 cờ nhầm xe tăng thêm. |
| XY+yaw | Giữ JS Fit thủ công, loại B Fit tự động | Sai yaw bus giảm ở biến thể có yaw, nhưng xấu hơn ở nhóm đứng yên toàn mini. B Fit đầy đủ làm IoU giảm ở 171/666 hộp. JS Fit làm giảm ở 61/666. |
| Chạm đất | Giữ nút thủ công và ngưỡng 22 cm hiện hành | JS Chạm đất giảm IoU ở 32/666 hộp. Có 25 mục tiêu có sai số đáy tăng hơn 5 cm theo chỉ số đáy. B theo bất định giảm IoU ở 45/666 hộp và đáy xấu >5 cm ở 33/666. Không đạt ưu tiên giảm MAE đáy 2 cm. |
| Ngoại suy | Giữ giới hạn đang dùng. Đo thêm CTRV trên holdout với tín hiệu kết thúc | Cải thiện toàn tập +0,0912 nhưng trên frame chung chỉ +0,0056. Hộp ngoài vòng đời nhãn tăng 354 → 765. Với bus hai mốc, xem F11, không suy tiếp sau F13. |
| Làm mượt hai chiều | Giữ Auto, chưa tích hợp | Tập đã đo giảm 0,0177 IoU. Arm đọc hai chiều chỉ có ý nghĩa sau khi đã có hai mốc. |

**Ưu tiên nếu nghiên cứu tiếp** — Tìm tín hiệu độc lập xác nhận đang quan sát đúng thân xe, đặc biệt khi chỉ thấy một mặt hoặc có hai xe sát nhau. Kiểm định trên các log mới với ngưỡng dừng đã khóa. Bằng chứng hiện tại không đủ đề xuất tích hợp module nào.

[Benchmark trước–sau](BENCHMARK_BEFORE_AFTER_VI.md) · [Protocol](protocol.md) · [Số đo ghép cặp](results/paired-summary.tsv)
