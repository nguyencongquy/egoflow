# Quy ước ghi sự kiện

Mỗi ghi nhận mang mã phiên, người giả danh, nhóm kinh nghiệm, build, task, mode, thứ tự, công cụ, nguồn bằng chứng và hai SHA-256 riêng của dữ liệu/mốc. `event_id` định danh biến cố. Hai echo của cùng biến cố dùng cùng ID. `gesture_id` nhóm một hành động kéo liên tục, lần giữ phím lặp, hoặc lệnh app tự phát sinh xác nhận. Quay lại làm hành động đó lần nữa dùng ID mới. `monotonic_ms` từ đồng hồ phiên; chỉ mã hóa thời gian, không thu phím, ảnh màn hình hay dữ liệu trình duyệt.

| Nhóm | Hành động |
|---|---|
| Chỉnh | draw, translate, resize, rotate, numeric_edit, class_edit, visibility_edit, lifecycle_edit, correction |
| Xác nhận | confirm riêng; giữ gesture với draw nếu bản thân draw tự tạo mốc |
| Điều hướng và xem | jump một lần, select, play và pause tính riêng, camera_expand, camera_zoom, camera_pan, camera_inspect, set_view |
| QC, xuất, sửa lại | jump_issue, qc_ack, qc_resolve, save, submit, export, undo, redo, cancel, reject_suggestion |
| Trạng thái vòng đời phiên | start, accepted, fail, timeout, abandon |
| Khoảng thời gian | wait, reviewer_work, review_queue, unrelated; ghi timestamp bắt đầu và thời lượng trên cùng đồng hồ |
| Không tính động tác | auto_generation, point movement, render, frame chạy qua khi Play, lặp server echo |

`track_alias`, `frame`, `origin`, `changed_fields`, `linked_issue`, `wait_ms` và `outcome` ghi theo mục đích. `origin=correction/rework` gắn sửa đã được nhận diện. `outcome=canceled/rejected` vẫn tính công nếu là thao tác của người. `accepted` chỉ ghi sau export và reviewer chấp nhận. Tăng revision, nút Save hoặc sinh keyframe tự động không làm tăng đếm gesture. Report có số mốc xác nhận, số mốc thực sự giữ trong export và số cặp track/frame từng chỉnh. Không cộng các cột này vào manual actions.
