# Pilot · Công gán nhãn ở cùng chất lượng

**Cổng mở pilot.** Proposal v0.6 tr. 11–12 yêu cầu nghiệm thu workflow và parity trước so sánh. Bản kiểm hiện tại chặn đo chính thức. Bộ này dùng để chạy fixture và chuẩn bị phiên được phép. [Quyết định](DECISION_VI.md) · [Parity](pilot/parity.json)

## Thiết kế đã khóa

- A là bản sao nguyên mã Studio 58942. B là CVAT 3D Track native ≥2.84.0, pin image, build, shortcut, cấu hình và mức chất lượng ảnh. Dùng nhảy khung và công cụ sửa sẵn có ở cả hai. Đo trên cùng máy, thiết bị điều khiển, phiên bản Chrome và điều kiện cache đã ghi. So hash dữ liệu và hash mốc riêng. Kiểm ảnh, hình học, ID, Outside và round trip trước phiên. Manual từng frame chỉ là đối chứng tùy chọn riêng.
- 11 clip thực nuScenes mini bao phủ bảy tình huống tr. 13, một clip nhiều track, một clip có ranh giới vòng đời và hai task mốc đầu cho sẵn. 9 task blank yêu cầu tự tìm và vẽ mốc đầu. Cue thô hướng/khoảng cách/lớp giống nhau, cần người chuẩn bị xác nhận duy nhất trước khi chạy. Hai task seeded dùng đúng mốc đầu do reviewer kiểm, không đưa mốc trong đoạn. Hai clip luyện tách frame và có khoảng đệm. Các clip mini đã được dùng trong nghiên cứu trước, kết luận chỉ có giá trị pilot hồi cứu.
- Seed 20261213. Bốn slot giả danh, hai mức kinh nghiệm, đối trọng AB/BA trong từng mức. Trong mỗi mức, mỗi task chạy một lần ở mỗi tool trên hai người khác nhau. Người dùng thấy mỗi clip chấm một lần. Thiết kế ghép task × kinh nghiệm, giữ blank/seeded riêng. Slot là lịch mẫu, chưa tuyển hoặc chạy người thật. Hai người chỉ đủ kiểm khả thi.
- Luyện riêng cùng thời lượng và cùng checklist. Bấm giờ trước khi tìm vật thể, kết thúc sau file export được chấp nhận. Ghi nộp lần đầu, tương tác, camera, QC, sửa và nộp lại. Loại hợp hai khoảng gián đoạn ngoài task và chờ reviewer. Tính hợp khoảng chờ hệ thống và lao động reviewer để ra thời gian hoạt động, tránh trừ hai lần. Timeout sơ bộ 900 giây và giữ mọi lượt đã giao, gồm fail/abandon. Không loại ca khó.
- Chấp nhận provisional khi đủ mọi hộp được giao, không trùng, ngoài đời, sai lớp, chuyển ID hay phân mảnh. Chấm hình học trên global XYZ ≤0,30 m, yaw ≤5°, IoU 3D ≥0,70. Đây là ngưỡng chẩn đoán lịch sử được dùng thử, proposal không ấn định. Báo recall IoU ≥0,95 riêng. Reviewer mù công cụ, ánh xạ ID cố định cấp track và xác minh cảnh mơ hồ bằng ảnh. Chốt tolerance và tiêu chuẩn với người phụ trách trước phiên thực.
- Báo completion và chất lượng mọi lượt trước. Manual actions trên cùng ngưỡng là chính, đồng báo giây, mốc giữ, sửa, navigation, QC và lao động reviewer. So tuyệt đối CVAT trừ EgoFlow và % chia trung bình CVAT. Mẫu số 0 trả undefined. Thời gian chưa đạt nhận cap, giữ thời gian thực chi. Accepted-only dùng chẩn đoán. Báo kết quả từng người và block, khóa margin pilot tạm 0 cho completeness/ID, 1 thao tác và 30 giây là mức đáng quan tâm dự kiến. Chạy nghiên cứu tiếp mới khóa cỡ mẫu và interval theo người/task/log, dựa trên độ biến thiên pilot. Quy trình parser lịch sử, gồm margin recall 0,01, chỉ thêm ràng buộc khi dùng lại, không cấp quyền tuyên bố nhanh hơn.

## Attribution

Đo preview bật/tắt ở thử nghiệm thứ hai sau khi có hai cấu hình tương đương. Giữ cùng mốc F0 và cue, bắt đầu trước câu lệnh jump, đo tới xác nhận mốc hai và kiểm geometry cuối. Ghép theo task và đổi thứ tự, giữ cùng phím tắt và workflow QC/ngoại suy. Bản sao hiện không có cờ tắt preview toàn workflow tương đương. Audit đã đo hình học hold global so giữ tọa độ LiDAR cũ. So blank không preview chỉ có thời gian hành vi sau khi hỗ trợ thiết lập phù hợp. [Hình học](results/preview-geometry.json)

## Cách dùng

1. Dùng [thẻ người làm](pilot/OPERATOR_VI.md), [thẻ reviewer](pilot/REVIEWER_VI.md) và [lịch phân công](pilot/assignments.csv).
2. Mở [observer](pilot/observer.html) trực tiếp. Ghi tay biến cố theo [từ điển](pilot/EVENT_DICTIONARY_VI.md). Dùng template JSONL trống riêng, lưu file người thật riêng khỏi test/mock.
3. Chuẩn hóa export và chạy quality gate, rồi chạy phân tích theo [lệnh tái lập](START_HERE.md). Dữ liệu reviewer cố định nằm ngoài payload được cung cấp cho người làm.

## Cơ sở phương pháp

- CVAT 3D object annotation, mục Tracking with cuboids, cho phép nhảy rồi chỉnh. Release v2.84.0 #11498 bổ sung chiếu cuboid lên ảnh hiệu chuẩn. Fixture dùng CVAT 3D layout `data/<frame>/`, sidecar `cvat-image-meta` v1 và cần smoke import native trên build mới. [Tracking](https://docs.cvat.ai/docs/manual/basics/3d-object-annotation/) · [Release](https://github.com/cvat-ai/cvat/releases/tag/v2.84.0) · [Định dạng dữ liệu](https://docs.cvat.ai/docs/workspace/tasks-page/#data-formats-for-a-3d-task)
- LATTE §IV-A–B cân bằng điều kiện thử và đo công cùng chất lượng. Pilot dùng clip khác nhau cho mỗi người ở mỗi tool. Sparse và occlusion vẫn vào mẫu số. [LATTE](https://arxiv.org/html/1904.09085)
- Wu và cộng sự §IV-A đo thời gian annotator cùng kết quả gán nhãn. Pilot phân tầng kinh nghiệm và giữ cả thời gian QC. Dữ liệu LiDAR gắn hạ tầng trong bài có đặc tính khác xe thu thập. [Annotator experiments](https://arxiv.org/html/2301.10732)
- nuScenes schema `sample_data`, `calibrated_sensor`, `ego_pose` và devkit `boxes_to_sensor` quy định camera có pose và đồng hồ riêng. Dùng tọa độ task cố định theo global trong fixture CVAT và map ID/lifecycle ổn định. [Schema](https://github.com/nutonomy/nuscenes-devkit/blob/master/docs/schema_nuscenes.md) · [Devkit](https://github.com/nutonomy/nuscenes-devkit/blob/master/python-sdk/nuscenes/eval/common/utils.py)
