# SOL07 · Quyết định

**Giữ Studio 58942 và các lựa chọn hiện có. Không tích hợp B1, T20 hoặc Bilateral.**

1. **Ngoài tầm F1:** 34/50. Cận này đã cho phép bất kỳ tâm nào trong hình vuông ±2,101 m quanh prior. Cả 34 đều trượt.
2. **Thiếu quan sát:** 24/50 có 0 điểm trong hộp GT F1, 42/50 có dưới 12. Trong 34 ca ngoài tầm, 18 cũng có 0 điểm. Đếm điểm trong box và mất quan sát là hai khái niệm khác nhau.
3. **Cứu xe thật:** T20 cứu một hộp, nhịp 0,18 s cứu một hộp khác trên xe đi 4,39 m trong một bước. Mỗi nhánh tăng 4/50 lên 5/50. Cả hai mất strict liên tục trước +4. B1 không tăng trên 50, có lợi thế trên 602 cặp đủ quan sát.
4. **Xe gần tĩnh và ID:** Sweep giảm strict gần tĩnh khoảng 4,85–6,33 điểm % so T2. B1 có thêm overlap đối thủ. T20 tăng overlap so T2 trên toàn bộ cặp, bản giãn giảm overlap nhưng vẫn làm hỏng nhiều hộp gần tĩnh. Chưa xác nhận ID độc lập trên các đoạn nghi ngờ.
5. **P và I ở cùng horizon:** P từ một hộp vẫn 0/50 tới +4/+8/+16. Restart sau F16 chỉ có lợi ngắn ở +4 với Damped; tới +16 hold dẫn. I dài 16 sạch, Bilateral 33/145, Auto/B0 37/145, Combined 34/145. Tập 50 xe chuyển động không nhánh nào đạt trọn gap16.
6. **Một phép thử tiếp theo:** Lấy mẫu khóa trước theo log ngoài mini, gồm xe có đủ điểm để phân biệt xe đi xa và xe gần tĩnh, kèm ca có xe cạnh tranh. Giữ cùng scan, mốc và lưới B1. Đo riêng recall strict trước prune và tỷ lệ gán đúng sau prune bằng ID đã kiểm thủ công. Chỉ xét thử nghiệm annotator khi cùng nhánh tăng strict liên tục tới +4 và không làm giảm strict ở nhóm gần tĩnh.

Giả thuyết cần phân biệt là crop thiếu điểm của chính xe, hoặc có box đúng nhưng mất khi chọn giả thuyết. Thử tách hai nguyên nhân trước khi tăng chi phí sweep hoặc thay bộ dự báo. [Bước đầu](FIRST_STEP_VI.md) · [Benchmark](BEFORE_AFTER_VI.md) · [Xem cục bộ](CONTACT_SHEETS_VI.html)
