# Kết quả kiểm toán công gán nhãn

| Loại bằng chứng | Thao tác, mốc và sửa | Thời gian | Chất lượng và danh tính |
|---|---|---|---|
| Người thật EgoFlow | PENDING | PENDING | PENDING |
| Người thật CVAT 3D Track | PENDING | PENDING | PENDING |
| Script Chrome, bản sao 58942 | 34 lệnh có ghi thời điểm, gồm 3 lượt vẽ, 5 xác nhận, 3 sửa trường nháp, 12 nhảy thường, 1 nhảy mốc, 1 nhảy issue, 1 Undo và 1 mở export | Khoảng 3,17 s cộng các lệnh được bấm giờ, gồm đợi phản hồi. Chưa tính thời gian tìm xe, bước setup, thao tác ngoài trace hay reviewer. | Tạo mốc, khôi phục nguồn propagated sau Undo, preview không xuất. Fixture TR-10 vẫn thiếu F3 sau release. |
| Script backend | Hai fixture qua toàn bộ TR-01…13, có 4 TR fail khi ghép bằng chứng render | Runtime từng lệnh trong JSON | Sanity ID/round trip đạt ở các fixture. Mục bắt buộc thiếu coverage không bị chặn. |
| Mock logger | 8 gesture, 3 chỉnh, 2 xác nhận và 2 track/frame đã chỉnh mỗi phiên | 7 s giả lập. Exclusion 0,3 s, system wait 0,9 s, reviewer 0,3 s. Lượt fail bị cap 10 s trong fixture | Một lượt mock đạt, một timeout và thiếu một hộp. Không dùng cột CVAT mock như phép đo. |
| Replay hình học | 2 mốc đầu, số mốc thêm trong bảng dưới | PENDING human | Đủ khung dự đoán trong đoạn. ID của target giữ cố định trong replay, danh tính thực cần reviewer. |

Tổng số phiên người thật đủ căn cứ **0**. Log cũ tìm được là replay/script, gồm test khoảng chờ, metadata và ca đã biết trước. Kết quả giữ nguồn `scripted` hoặc `simulated` và cờ so sánh người thật false. [Chrome và lệnh](results/browser-results.json) · [Backend](results/studio-backend.json) · [Mock](results/dry-run.json)

## Ba ví dụ

- **Thành công.** Mở scene thật 0916 có 0 hộp F0. Vẽ, K, jump F4, một preview đúng ID, K lưu mốc hai. Reload và nhảy mốc trên cùng ID. API xác nhận mốc và Undo. [Trace](results/browser-results.json)
- **Khó.** Nhảy ba track có mốc F0 nháp tại F4, API trả ba ID nhưng 3D chỉ vẽ một mesh và một label preview. Cần chọn từng track để gọi hộp. Nhánh toàn bộ preview ở 3D và các view liên quan bị cắt trước renderer. [Trace](results/browser-results.json) · [Ảnh](results/three-track-jump.png)
- **Trượt.** Xóa F3 trong đoạn bắt buộc. Accept Segment nhận 5 hộp hiện có, không báo thiếu. Sau resolve issue kỹ thuật thử, submit/approve/release đều thành công dù F3 vẫn thiếu. Điều này chặn benchmark cùng chuẩn đầu ra. [DB fixture](results/studio-backend.json)

## Một mốc thêm có thể đổi nhiều khung

Dùng Auto đóng băng, 145 đoạn trên cùng điểm bắt đầu ở mỗi gap. Kiểm một midpoint đã chọn theo chỉ số, thêm GT oracle khi tại đó trượt, tính lại mọi khung bị ảnh hưởng trước khi chấm. So oracle biết trước IoU thấp nhất để tách giá trị của chọn khung. Mốc thêm là số placement tương đương hình học. Không quy đổi thành số click hay giây.

| Gap | Số frame fail ban đầu | Midpoint 145 lượt kiểm, mốc thêm | Fail còn lại | Frame tốt bị phá | Số đoạn strict trước → sau |
|---|---:|---:|---:|---:|---:|
| 4 | 57 | 23 | 22 | 2 | 116 → 128 |
| 8 | 298 | 53 | 121 | 6 | 80 → 97 |
| 16 | 1.032 | 88 | 619 | 10 | 37 → 55 |

Ở gap16, 88 mốc chuẩn cứu 423 khung và phá 10, còn ròng 413 khung. Với 435 lượt kiểm midpoint, 192 mốc thêm còn 267 lỗi và 67/145 đoạn đạt. Oracle chọn lỗi nặng nhất với 145 lượt kiểm thêm 108 mốc, còn 546 lỗi và 81 đoạn đạt, phá 24 khung. Sự khác nhau về số mốc phải được đưa vào mẫu số khi so review. Ở SOL04 cùng **395 lượt kiểm** lần thứ nhất, midpoint/risk/two-stage còn **1.231/1.352/1.202** lỗi và thêm **141/119/150** mốc. Gợi ý không tự chứng minh giảm số sửa nếu mục tiêu chất lượng chưa bằng nhau. [Replay từng bước](results/correction-replay.json) · [Tổng hợp](results/correction-summary.json) · [SOL01–08](SOL01_08_EVIDENCE.csv)

## Preview và các claim cũ

Diagnostic preview giữ global ở stationary T02 lệch 0,387 m tại mốc thử thứ hai, so 22,731 m nếu giữ tọa độ LiDAR cũ. T06 xe chạy đều vẫn lệch 34,792 m với world hold. T10 world hold lệch 10,579 m, còn cố định theo ego lệch 1,024 m ở clip đó. Bản tắt hẳn preview không có hộp để tính sai số. Chưa tìm thấy cờ bật/tắt tương đương cho cả workflow. [Hình học](results/preview-geometry.json)

SOL08 guard ở 0103 F2 từ chối và phát lại `state.current`, tức hộp tin cậy gần nhất, ghi `association_guard`. Sai XYZ 8,764 m trên ca này. Đây là câu hỏi về chi phí tìm lại xe và tín hiệu draft, chưa sửa code. [Bảng SOL08](../EgoFlow-Sol08-Center-20261213T055956+0700/results/case-checks.json) · [Nhánh emit](../EgoFlow-Sol08-Center-20261213T055956+0700/research/common08.py:37)

Legacy parser từ chối đầu vào trống, scripted và thiếu cặp. Các ca giả mạo schema cho thấy flag cũ vẫn true khi các lượt đều là round 1, có duplicate, cùng hash seed rỗng trên dữ liệu khác nhau, thiếu completeness/ID, hoặc Studio chậm hơn 4 giây. Lớp audit riêng kiểm hash cả asset, assignment, cửa thời gian, quality và parity. Không có thay đổi parser sản phẩm. [Test legacy](results/legacy-audit.json) · [Phân tích](audit/effort.py)
