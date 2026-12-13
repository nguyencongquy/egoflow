# Đối chiếu đề án v0.6 · Bản sao A

Điều khoản đọc ở trang 2–13. Service, Chrome và Node chạy trên bản sao. 89 bài Python và 5 bài Node qua. Đường thử Adaptive chỉ dùng script ngoài Studio. Bản A phục vụ phiên sống và cả hai cây nghiên cứu được đối chiếu SHA. [Service](audit/service-audit.json) · [Chrome](audit/browser-audit.json) · [Python](logs/python-tests.log) · [Node](logs/node-tests.log)

| Mã | Quan sát |
|---|---|
| TR-01 | Jump F4 giữ ID. Esc bỏ nháp. Revision giữ nguyên. |
| TR-02 | Ba track một mốc, không có hộp lan truyền. |
| TR-03 | A thêm F4, F1–F3 nội suy, F5–F8 ngoại suy. B/C chỉ có F0. |
| TR-04 | A thêm F7, F5–F6 nội suy, F8–F10 ngoại suy, bảo toàn F0/F4. |
| TR-05 | A thêm F8, F9 còn, F10 bị thu hồi. |
| TR-06 | Xóa F8/F7/F4, A còn F0. ID B/C giữ nguyên. |
| TR-07 | Đóng/mở store giữ track và mốc. Chrome reload rồi jump. Prev/next anchor chưa replay riêng. |
| TR-08 | Exit từ F7 chặn box và preview. Mốc bảo vệ sinh conflict. Undo phục hồi. |
| TR-09 | QA chọn đúng ID/F2. Trạng thái acknowledged bị từ chối. Cập nhật resolved giữ mốc. Lỗi một phần có sẵn. |
| TR-10 | Export loại Preview, giữ revision. Kiểm import, uniqueness và roundtrip trong suite. Chưa đo đủ cổng nghiệm thu báo thiếu. |
| TR-11 | API trả ba preview, UI vẽ một. Lỗi baseline. |
| TR-12 | F12 giữ ID nhưng không có preview sau đuôi F8. Lỗi baseline. |
| TR-13 | Trước start/sau exit không hiện cuboid/preview trong fixture service. |
| CAM-01 | Sáu kênh ảnh thật, sample-token, timestamp, pose, K đối chiếu trên năm frame và trình duyệt. |
| CAM-02 | 240 phép chiếu, 100 trước near-plane, lệch tối đa 1,60×10⁻⁸ px so SciPy. |
| CAM-03 | Sửa X/yaw/W đổi overlay. Zoom/resize read-only trên fixture. Chưa đo mọi tổ hợp pan. |
| CAM-04 | Thiếu calibration báo riêng, sau camera/ngoài ảnh loại, giao near-plane/biên vẫn có overlay. |
| CAM-05 | QA F2 chọn đúng track, sáu kênh báo Δ ms. Các camera dùng riêng timestamp và pose. |

Service gọi guided_review.suggest_check_frame và gap_calibration.recommend_deployable_interval, nhánh input dựa nguồn mốc và lịch sử. Segment review theo khoảng gọi gap_calibration, còn rule hình học chất lượng nằm trong quality. Đường lan truyền theo ca dùng propagate và motion_adapters, farthest_pair_eval chỉ để đánh giá offline. lidar_refiner đi theo runner WP4 thử nghiệm, lidar-fit.js ở nhánh UI trên điểm frame đang hiển thị khi người dùng chọn Fit. P0/P2 mới dùng full scan bên ngoài UI. independent_scorer chấm sau chính sách. C09 2A/MA dùng checkpoint local đã phơi nhiễm, mã SHA trong input hashes. Fallback và class family có trong từng dự đoán của benchmark. Nguồn mốc tay Bendy giữ nguyên khi so Rigid. Khuyến nghị service thật, proxy mô phỏng và oracle xuất riêng.

[Chiếu camera](results/named-camera-projection.json) · [CAM-04](audit/camera-edge-browser.json) · [Chẩn đoán TR-11/TR-12](TR11_TR12_DIAGNOSIS.md) · [Checkpoint và hash](results/input-hashes.json)
