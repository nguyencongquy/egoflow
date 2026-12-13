# Nghiệm thu phạm vi G05-T039 / N1-02B

Proposal v0.6 tr. 2–6 và 9–13 là thẩm quyền nghiệp vụ cho audit này. Tr. 11–12 khóa nghiệm thu chức năng trước đo người thật. Người dùng ưu tiên **ít thao tác tay**, proposal hỏi thêm **thời gian hoàn thành**. Ý mentor về khoảng nội suy xa nhất được ghi theo lời kể trong SOL03, chưa thấy tài liệu ký áp chuẩn strict 16 bước. Các ngưỡng strict, recall IoU ≥0,95, cap bốn frame/hai giây và cách chọn cohort là các quyết định kỹ thuật khác nhau. Smart Jump/3D SOT nằm ngoài MVP ở tr. 10 và 12. [Proposal trang 11](inputs/proposal-p11.txt) · [Trang 12](inputs/proposal-p12.txt) · [Trang 13](inputs/proposal-p13.txt) · [Tóm tắt lịch sử](SOL01_08_EVIDENCE.csv)

| Test | Nguồn và mã chạy | Kết quả bản sao mới | Trạng thái | Tác động và tiêu chí đóng |
|---|---|---|---|---|
| TR-01 | tr. 2–4,11 · service._frame_previews, StudioController._frameBoxes | F0→F4 một track giữ ID, một preview hiển thị, không sinh F1–F3. Hủy giữ revision. | PASS | Xem nháp trước xác nhận. |
| TR-02 | tr. 2,11 · service._sync_track_predictions | A/B/C chỉ có F0. | PASS | Mốc xét theo từng ID. |
| TR-03 | tr. 4,11 · upsert_box, compute_bounded_extrapolation | F0/F4 tạo F1–F3 và F5–F8 trên hai fixture, B/C không đổi. | PASS | Tạo hộp sau mốc hai. Xem giới hạn timestamp dưới bảng. |
| TR-04 | tr. 4,11 · upsert_box | Thêm F7 giữ F0/F4, vùng nhãn tới F10. | PASS | Tính lại đúng đoạn trong fixture. |
| TR-05 | tr. 4,11 · compute_bounded_extrapolation | Thêm F8 rút đuôi tới F9, thu hồi F10. | PASS | Ít khung phải dọn sau thu hẹp. |
| TR-06 | tr. 2,11 · delete_box | Xóa F8/F7/F4, A chỉ còn F0, B/C giữ nguyên. | PASS | Không sửa các track khác. |
| TR-07 | tr. 9,11 · store.list_track_boxes, StudioController._jumpKeyframe | Mở store lại giữ ID, Chrome reload rồi dùng phím mốc sau đến F4 đúng ID. | PASS | Khôi phục và nhảy trực tiếp. |
| TR-08 | tr. 2,11 · apply_track_op mark_absence, undo | End tại F6 thu hồi nháp sau đó, xung đột khi còn mốc F8 được chặn, Undo giữ ID. | PASS | Không buộc người làm dựng lại mốc đã xác nhận. |
| TR-09 | tr. 6,9,11 · update_issue, _renderQaPanel | Bấm issue vào đúng khung và ID. API từ chối acknowledged, giao diện chỉ Resolve/Wontfix. Sau sửa mốc, issue cũ vẫn open. | FAIL | Tách Tiếp nhận khỏi Xử lý, gắn issue với phiên bản nhãn và kiểm hết hiệu lực sau edit/withdraw. |
| TR-10 | tr. 2,6,11 · accept_segment, transition_workflow, release_scene | Xóa F3, accept không báo thiếu. Submit, approve và release vẫn thành công. Export/reimport không sinh preview hay duplicate. | FAIL | Đối chiếu coverage theo phạm vi task, báo frame/ID thiếu và kiểm export trước nghiệm thu. |
| TR-11 | tr. 2–3,11 · _frame_previews, _frameBoxes, viewer3d.setBoxes | API có ba preview. Renderer dữ liệu thật chỉ nhận một preview đang chọn. | FAIL | Hiện đủ ba ID tạm, chỉ một đối tượng sửa. Xác nhận một và đối chiếu lưu trạng thái hai ID còn lại. |
| TR-12 | tr. 3–4,11 · _frame_previews, _beginNextAnchor | F0/F4 có nhãn tới F8. F12 trống với A, phải bấm K thêm để mở nháp, F9–F12 không bị lưu. | FAIL | Tách preview ở đích khỏi tính đuôi. Jump F12 tự tạo nháp A từ F4, giữ revision và export. |
| TR-13 | tr. 2–3,11 · _frame_previews và absence | Trước start/sau end không hộp, kiểm xung đột mốc muộn. | PASS | Phân biệt ngoài đời và chưa có nhãn. |
| CAM-01 | tr. 5,12 · get_frame_camera_image, renderCamera | 6/6 ảnh trên nuScenes, sau jump mỗi ảnh hiện offset riêng. Thiếu scan kiểm riêng. | PASS | Kiểm đối tượng cùng dữ liệu. |
| CAM-02 | tr. 5,12 · cameraModel | 240 điểm, 100 ở trước camera, sai số tối đa 1,60×10⁻⁸ px. Bao gồm pose riêng từng sensor. | PASS | Kiểm hình học dùng dung sai 10⁻⁵ px. |
| CAM-03 | tr. 5,12 · renderCamera, enablePan, inspector | Đổi tâm/rộng/yaw đổi pixels overlay, riêng zoom, pan và resize chạy, ID hit giữ. Chưa đo sai lệch pixel sau resize độc lập. | PARTIAL | Đo sự trùng overlay/ảnh bằng điểm kiểm trước/sau pan/zoom/resize. |
| CAM-04 | tr. 5,12 · overlay, cameraModel | 404 một ảnh hiện lỗi riêng. Thiếu calibration hiện cảnh báo và không hit. Fixture renderer kiểm cả sau camera, ngoài ảnh, cắt mặt gần và cắt biên. | PASS | So ảnh không overlay khi behind/ngoài ảnh, overlay khi cắt biên. |
| CAM-05 | tr. 5–6,12 · _renderQaPanel, cameraModel | Click issue chọn đúng ID và frame, sáu nhãn offset dùng camera riêng. | PASS | Xem ảnh cần thiết qua một lệnh jump. |

Nguồn mã là bản sao dưới `scratch/studio/n1_02b`. Phép chạy [backend](audit/studio_fixture.py), [Chrome](audit/browser.cjs), [camera math](audit/camera_check.mjs) và [camera biên](audit/camera_edges.cjs). Bằng chứng [API/DB](results/studio-backend.json), [Chrome](results/browser-results.json), [camera](logs/camera-math.log), [suite](logs/studio-unittest.log).

**Cap và ví dụ.** Proposal tr. 4 đặt cận số frame (K₂-K₁). Runtime dùng cả bốn frame và hai giây từ mốc cuối, bao gồm đúng 2.000.000 µs. Fixture bất quy tắc loại điểm 2.000.001 µs. F0/F4 trên 0916, F8 cách F4 **1.998.912 µs** nên có hộp. Ca P0 lịch sử F10→F14 **2.000.620 µs** nên dừng F13 mặc dù cận chỉ số còn xa. Giữ nguyên policy hiện tại. Hai mốc không tự nhân thêm mốc. Proposal cho phép preview sau tail riêng, bất đồng ở TR-12.

**Parity và formal benchmark — BLOCKED.** CVAT server/ui v2.74.1 đang chạy cục bộ. Chưa có v2.84.0 đáp ứng phép chiếu native và round trip. Kiểm số học gói ZIP T06 trên sáu camera, không suy parity theo tên version. Cap và missing warning cần được kiểm cùng task đời track. [Build](logs/cvat-local-build.txt) · [Checklist và fixture](pilot/CVAT_PARITY_VI.md)
