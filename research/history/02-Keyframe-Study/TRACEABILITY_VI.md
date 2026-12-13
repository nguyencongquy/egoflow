# Đối chiếu đề án v0.6 · Baseline A, các bản sao

Đọc trang 2–13 và kiểm trang 4, 7, 11–13 theo ảnh render. Đề án quy định nghiệm thu chức năng và so chất lượng/CVAT cùng điều kiện. Nghiên cứu riêng về khoảng xa nhất dùng tiêu chuẩn strict EgoProp và ngưỡng rủi ro khóa trong protocol. Ý mentor do người dùng thuật lại là mục tiêu “nội suy dài nhất”. [Trang 11](inputs/proposal-p11.txt) · [Trang 12](inputs/proposal-p12.txt) · [Ảnh các trang trọng tâm](inputs/proposal-review.png)

| Mã | Phép kiểm và kết quả baseline | Tình trạng | Bằng chứng |
|---|---|---|---|
| TR-01 | Một mốc F0, jump F4 giữ ID chọn; Esc bỏ nháp; revision không đổi | PASS | [Chrome](results/browser-audit.json) |
| TR-02 | Ba track có một mốc mỗi track, không hộp lan truyền | PASS | [Service](results/service-audit.json) |
| TR-03 | A thêm F4, F1–F3 nội suy, F5–F8 ngoại suy; B/C chỉ F0 | PASS | [F0/F4](results/service-audit.json) |
| TR-04 | A thêm F7, giữ F0/F4, F5–F6 nội suy và F8–F10 ngoại suy | PASS | [F0/F4/F7](results/service-audit.json) |
| TR-05 | A thêm F8, dự đoán chỉ F9, F10 bị thu hồi | PASS | [F7/F8](results/service-audit.json) |
| TR-06 | Xóa F8, F7, F4; A còn đúng F0, giữ ID của B/C | PASS | [after_deletes](results/service-audit.json) |
| TR-07 | Đóng/mở store lại giữ ID, mốc và revision; Chrome reload rồi jump | PASS trên fixture, nhảy prev/next mốc chưa replay riêng lượt này | [Service](results/service-audit.json) · [Chrome](results/browser-audit.json) |
| TR-08 | End Track từ F7 trở đi dừng box; xung đột mốc sau được bảo vệ, Undo phục hồi | PASS | [Khoảng vắng và conflict](results/service-audit.json) |
| TR-09 | Click QA nhảy F2/chọn đúng ID. A chỉ có open/resolved/wontfix; acknowledged bị từ chối. Việc cập nhật issue giữ nguyên mốc | FAIL một phần của A. Trạng thái tiếp nhận và chuyển hết hiệu lực chưa đủ | [QA service](results/service-audit.json) · [Chrome](results/browser-audit.json) |
| TR-10 | Export loại Preview, unique per track/frame từ schema, revision không đổi | PASS phần export; cổng báo thiếu trước nghiệm thu chưa kiểm trọn | [Hash export](results/service-audit.json) |
| TR-11 | API F4 có 3 preview riêng, UI vẽ **1/3** vì lọc track được chọn | FAIL của A theo đề án. Hành vi P0 được giữ | [Ảnh F4](results/TR11-selected-only.png) · [Chrome](results/browser-audit.json) |
| TR-12 | A có F0/F4, F12 giữ selection, **0 box và 0 preview của A** | FAIL của A theo đề án. Hành vi P0 được giữ | [Ảnh F12](results/TR12-after-bounded-tail.png) |
| TR-13 | Kiểm trước start và sau exited_scene, không nối lại | PASS | [Kiểm exit](results/service-audit.json) |
| CAM-01 | 6 kênh đúng sample, so sample-data token, timestamp, pose và K với bảng nuScenes cho 5 frame; mở ảnh thật Chrome | PASS | [Metadata](results/camera-metadata.json) · [Chrome](results/browser-audit.json) |
| CAM-02 | 240 tọa độ 3D trên 5 frame × 6 camera; 100 điểm trước near plane đối chiếu pixel với phép ghép pose SciPy độc lập | PASS, max **1,60×10⁻⁸ px** | [Log camera](logs/service-audit.log) |
| CAM-03 | Sửa X/yaw/W, overlay đổi; zoom, không tăng revision | PASS về đồng bộ và read-only. Chưa đo pixel sau mọi tổ hợp resize/pan | [Chrome](results/browser-audit.json) |
| CAM-04 | Thiếu calibration báo riêng, zero hits. Sau camera và ngoài FOV không vẽ. Cắt near-plane và biên ảnh có overlay hợp lệ | PASS trên fixture | [Ảnh thiếu calibration](results/CAM04-missing-calibration.png) · [Browser clipping](results/camera-edge-browser.json) |
| CAM-05 | Click QA F2 chọn đúng track; sáu ảnh báo Δ ms, projection dùng pose riêng theo CAM-02 | PASS trên fixture | [QA camera](results/browser-audit.json) · [Metadata](results/camera-metadata.json) |
| T08 · CVAT | Cần parity công cụ và đo người dùng theo thứ tự đối trọng | PENDING | [Protocol](CVAT_PROTOCOL_VI.md) |

Mọi hành động browser thực hiện trên Chrome riêng và DB kiểm thử. Chạy 89 Python/5 Node trên copy. SHA-source trước/sau giống nhau; 58942 còn chạy. [Kiểm chứng nguồn](results/independent-check.json)
