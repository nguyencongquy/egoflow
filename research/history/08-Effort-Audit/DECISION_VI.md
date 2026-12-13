# Quyết định demo-day · Sửa cổng nghiệm thu trước pilot

**Có thể demo hôm nay** cảnh trống trên bản sao Studio, vẽ và xác nhận mốc đầu, nhảy tới nháp của track đang chọn, xác nhận mốc hai, nội suy và đuôi có cap, kiểm sáu ảnh, nhảy tới issue, hoàn tác và xem export. Geometry của nháp sau một mốc giữ pose thế giới và bù chuyển động ego.

**Chưa biết số thao tác hoặc số giây tiết kiệm so với CVAT.** Có 0 phiên người thật đủ parity và chất lượng chung. Vòng Chrome đo lệnh script và thời gian chạy của fixture. Replay thêm mốc đo lỗi hình học còn lại. Hai nguồn chưa đo công tìm xe, sửa và xác minh của annotator.

## Backlog tối thiểu theo tác động

1. **TR-10 · Chặn nghiệm thu thiếu nhãn.** Trong fixture F0/F4, xóa F3 rồi Accept Segment, approve, release. Bản sao hiện phát hành dù thiếu F3. Đạt khi cùng thao tác báo đúng frame/ID cần bổ sung, bảo toàn Outside và không xuất preview, nhãn trùng hay nhãn ngoài đời.
2. **TR-11 và TR-12 · Khôi phục preview tự động khi jump.** Ba track chỉ có F0 phải hiện đủ ba nháp tại F4, xác nhận một không sửa hai track còn lại. Với A có F0/F4 và đuôi tới F8, F12 phải hiện nháp A từ F4 ngay sau jump. Kiểm giữ revision và export F9–F12.
3. **TR-09 · Tiếp nhận và làm mới QC.** Click issue đi đúng ID/frame. Ghi tiếp nhận riêng mà không đổi hình học/mốc. Sửa hoặc rút hộp phải làm cảnh báo cũ hết hiệu lực hoặc cập nhật.
4. **Đóng parity và CAM-03.** Build CVAT ≥2.84.0 riêng, dùng fixture sáu ảnh và vòng import/export. Kiểm độ khớp pixel sau pan/zoom/resize trước đo người. [Ma trận](TRACEABILITY_VI.md) · [CVAT parity](pilot/CVAT_PARITY_VI.md)

**Một bước tiếp theo:** Mở vòng sửa nghiệm thu trên bản sao, bắt đầu bằng test TR-10 ở trên, rồi phát lại toàn ma trận trước khi mở pilot AB/BA. Giữ SOL02–08 làm bằng chứng nghiên cứu và dừng ở quyết định này. [Bộ pilot](PILOT_PROTOCOL_VI.md) · [Kết quả](RESULTS_VI.md)
