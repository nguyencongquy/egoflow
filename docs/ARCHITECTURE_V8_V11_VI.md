# EgoFlow · Kiến trúc đề xuất cho Studio và V8–V11

**Trạng thái: đề xuất để review.** [PR #4](https://github.com/trahoangdev/n1-02b-egoflow/pull/4) nối V6/V7 với UI dev. [PR #5](https://github.com/trahoangdev/n1-02b-egoflow/pull/5) bàn giao bằng chứng nghiên cứu. Tài liệu này mô tả cách ghép hai phần trong tương lai. Các giao diện bên dưới chưa triển khai trên main.

**Quyết định cần team duyệt** là cho người gán nhãn so sánh hộp hiện tại với một đề xuất có căn cứ trên LiDAR. Giữ nguyên mốc đã xác nhận. Đánh giá khả năng giảm số lần sửa và thời gian đạt cùng chất lượng.

## 1. Đường đi của một đoạn F0–F16

```mermaid
flowchart TD
    A["Hai mốc đã xác nhận cùng Track ID"] --> B{"Đoạn liên tục và đúng phiên bản?"}
    B -->|Không| X["Dừng ở ranh giới và giữ bản cũ"]
    B -->|Có| C["V7 Auto tạo nháp gốc ở F1–F15"]
    C --> D{"Khung có hộp?"}
    D -->|Thiếu| E["V8 motion tìm từ hai đầu"]
    D -->|Có| F["V8 quality xếp lịch kiểm tra"]
    E --> G["V9 tách nền và cụm theo scan hiện tại"]
    F --> G
    G --> H["V10 quỹ đạo và ứng viên"]
    G --> I["V11 hình dạng nhiều khung và hai đầu xe"]
    H --> J["Giữ hộp gốc và so từng đề xuất"]
    I --> J
    J --> K{"Đủ điểm, nhất quán ID và còn đúng revision?"}
    K -->|Không| X
    K -->|Có| L["So sánh nháp trong Studio"]
    L --> M{"Người dùng xác nhận K?"}
    M -->|Có| N["Lưu qua Studio, ghi nguồn và tính lại đoạn bị tác động"]
    M -->|Không| X
```

Không lấy đầu ra QC từ đợt trước làm đầu vào cho đợt sau. V10 và V11 là hai nhánh sinh và chọn ứng viên. Mỗi nhánh được đánh giá trên cùng đầu vào V7. Chưa có số đo cho hệ kết hợp. Không cộng số hộp được cứu giữa các nhánh.

## 2. Chọn đường chạy theo dữ liệu người dùng đang có

| Tình huống | Dữ liệu được phép đọc | Xử lý và đầu ra |
|---|---|---|
| Một mốc F0, chưa có scan mới | Mốc và scan F0 | Chưa xác định vận tốc. Không hứa dự báo dài hoặc tự xác nhận mốc mới. |
| F0, đã có chuỗi scan ghi sẵn | Scan đến giới hạn đoạn, không nhãn tương lai | [Guide](../research/guide_v7/policy.py) gợi ý khung để xem. Có thể thử [kiểm ngược](../research/guide_v7/proposal.py) riêng. Đo thời gian tìm mốc và số lần phải lùi lại. |
| Hai mốc lịch sử F19, F20, dự báo F21 | Lịch sử tới F20 và thời điểm đích | [V6](../research/guide_v7/v6.py) tạo dự báo. Không đọc scan F21, ảnh tương lai hoặc mốc sau F20. Đuôi Studio giới hạn bởi khoảng cách hai mốc, 4 bước và 2 giây. |
| Đã mở scan F21 | Lịch sử và scan F21 | V6 update khi bấm Fit trên nháp +1. Báo riêng kết quả sau khi có scan. |
| Đã đặt F0 và F16 | Hai mốc, thời gian và scan trong đoạn | Nội suy ngoại tuyến hai chiều theo sơ đồ. Không dùng 15 nhãn giữa, ID tham chiếu, nhóm chuyển động tính từ đáp án hay nhãn QC để chọn hộp. |
| Người dùng đang chỉnh mốc | Hộp người dùng và scan hiện tại | [Fit V7](../research/guide_v7/v7.py) tạo bản xem trước. Người dùng quyết định lưu. |

Vận tốc tính theo timestamp trong hệ global sau khi bù chuyển động xe thu dữ liệu. Trạng thái chuyển động giữ tâm, vận tốc, yaw, độ tin cậy theo thời gian. Hộp hiển thị lưu hình học có bằng chứng trên scan hiện tại. Mất một mặt xe có thể làm tâm cụm điểm dịch chuyển. Không dùng trực tiếp thay đổi đó làm vận tốc xe.

## 3. Trách nhiệm từng thành phần

| Thành phần | Mã để đọc | Giới hạn trước khi triển khai |
|---|---|---|
| V8 motion | [candidates và solve](../research/V8_motion/bidir.py) | Chỉ thử bù khung trống đủ quan sát. Không bắc cầu qua Outside. Hai hướng đồng ý vẫn có thể cùng bắt nhầm xe. |
| V8 quality | [đặc trưng](../research/V8_quality/quality.py), [xếp hạng](../research/V8_quality/rank.py) | Dùng để ưu tiên review. Không đưa cột ok, nhãn tham chiếu hay log ID vào đặc trưng. Điểm mô hình chưa hiệu chuẩn thành xác suất đúng. |
| V9 | [generate](../research/V9_cluster/cluster9.py) | Đề xuất nhiều cụm sau lọc nền. Ghi lại phần điểm bị mất, điểm mới, chồng lấn với xe khác và độ hở từng mặt. |
| V10 | [trajectory, proposals, describe](../research/V10/features.py) | Tìm lại khi đổi tốc, xét hướng và tính liên tục. Tách chỉ số có ứng viên đúng khỏi chỉ số chọn đúng. |
| V11 | [mô hình trong hệ vật thể](../research/V11/temporal.py) | Dùng các khung lân cận để nhận dạng mặt trước/sau. Chỉ điểm scan đích quyết định biên hộp. Không kéo dài hộp theo kích thước xe giả định. |
| Studio | [điểm nối PR #4](https://github.com/trahoangdev/n1-02b-egoflow/blob/3623d52/backend/egoflow_lidar/runtime.py) | Chỉ dịch vụ Studio được lưu nhãn. Bộ suy luận chỉ trả nháp. Thiếu mô hình, hết thời gian, lỗi đọc scan hoặc kết quả cũ đều giữ hộp gốc. |

Các script select10 và select11 đang huấn luyện và đánh giá theo log. Khi tích hợp cần tách huấn luyện ngoại tuyến khỏi suy luận, khóa phiên bản mô hình, thứ tự đặc trưng và tiền xử lý. Không gọi script nghiên cứu trực tiếp từ API. Không so trực tiếp điểm số của hai mô hình khác thang. Nếu hai nhánh bất đồng về ID hoặc hướng và chưa có quy tắc đã kiểm chứng, trả về yêu cầu kiểm tra thủ công.

## 4. Hợp đồng đề xuất cho backend và frontend

Yêu cầu gồm scene, revision, track, loại tác vụ, mốc đã xác nhận, khung đích và giới hạn thời gian được đọc. Backend lấy dữ liệu theo các khóa này từ snapshot của phiên. Tách bộ chấm tham chiếu khỏi tiến trình suy luận. Ví dụ dưới đây là dữ liệu minh họa khi hai hướng bám khác xe.

```json
{
  "scene": "example",
  "revision": 12,
  "track": "car-1",
  "task": "interval",
  "anchors": [0, 16],
  "frame": 8,
  "baseline": "v7_interval",
  "status": "keep",
  "reasons": ["identity_conflict"],
  "candidate": null,
  "requires_confirmation": true
}
```

- **keep** giữ nguyên. **preview** có một ứng viên. **no_support** không tạo hộp. **outside** ngắt đoạn. Không ghi nhãn chỉ vì nháp được hiển thị.
- Nếu có candidate, trả center_xyz đơn vị mét trong hệ global, size_wlh theo rộng–dài–cao, rotation_wxyz là quaternion chuẩn hóa, phiên bản thuật toán, chỉ số điểm hỗ trợ và lý do chọn. Chuyển sang hệ LiDAR theo pose tại khung đích đúng một lần.
- UI dùng lại Fit, so sánh trước/sau, K và hoàn nguyên. Đổi scene, track, frame, revision hoặc chỉnh nháp trong lúc chờ thì bỏ phản hồi cũ. Khi K, backend kiểm lại revision, quyền sửa và ranh giới. Hoàn tác phải phục hồi hình học và nguồn ban đầu.
- Che một phần và còn đủ điểm của đúng vật thể thì gắn Occluded. Mất hoàn toàn trên LiDAR và các camera do che hoặc rời cảnh đã xác minh thì đánh Outside theo quy ước demo. RGB còn thấy nhưng LiDAR không đủ thì không vẽ cuboid. Không suy ra Outside chỉ vì hộp dự báo rỗng. Kiểm tra cụm lân cận trước để loại trường hợp hộp đã lệch. RGB chỉ hỗ trợ ID và vật cản.
- Bảo vệ mốc thủ công và hộp đã duyệt. Với khung bắt buộc chưa có nhãn hợp lệ, báo frame và Track ID, chặn nghiệm thu. Không biến thiếu dữ liệu thành kết quả đạt.

## 5. Cách đọc số liệu trước khi duyệt

[JSON và phép kiểm của PR #5](https://github.com/trahoangdev/n1-02b-egoflow/blob/5654801/research/V8_V11_VI.md) tách các tập sau.

| Câu hỏi | Số liệu đã có | Quyết định |
|---|---|---|
| Có thể thay tự động toàn bộ bằng V11? | Trên 706 vị trí, V7 đạt 275, V10 đạt 330, V11 đạt 341. V11 cứu 86, phá 20 so với V7. | Cho xem trước, chưa thay hàng loạt. |
| Có nên bỏ V10? | Trong 89 lỗi cũ, V10 sinh ứng viên đạt ở 15 vị trí, V11 ở 10. Hạng đầu đạt lần lượt 5 và 2. | Đo phần bổ sung của mỗi nhánh trên cùng khóa trước khi loại. |
| V11 đạt 426/1.035 có nghĩa gì? | Bản sao QC tích lũy có đối chiếu đáp án. V7 ban đầu đạt 357. Chỉ 1/71 đoạn đạt cả 15 khung. | Không gắn 426 cho suy luận tự động. |
| Demo 51/51 có chứng minh nội suy dài ổn định? | 8 ca tuyển chọn, 9 đoạn, 53 vị trí và 2 thiếu tham chiếu. Tập 71 đoạn tách riêng. | Dashboard ghi rõ mẫu số, loại mốc và số đoạn đủ nhãn. |

## 6. Kiểm thử và bàn giao

1. **Backend** chạy song song trên bản sao với cùng mốc, ID, timestamp, tập scan và ngân sách ứng viên. So V7, từng nhánh và bản kết hợp. Lưu ứng viên trước lọc, hạng đầu, nháp cuối, lý do từ chối, độ trễ p50/p95. Giữ kết quả cũ khi tắt tính năng.
2. **QC** kiểm 8 ca, nhóm 706, 188 và 71 đoạn riêng. Với ca 05, F4–5 Outside không sinh hộp. Với ca 04, F23–24 thiếu tham chiếu không tính là đạt. Với ca 07, thay đổi toàn bộ scan sau F20 phải giữ nguyên dự báo F21. Với ca 08 kiểm đủ F14–28. Thử thêm khung xe đi sát nhau, mốc lệch và phản hồi tới muộn.
3. **Dashboard** hiển thị số đạt, cứu, phá, bỏ trống, thiếu tham chiếu, sai ID, tâm XYZ, yaw, IoU 3D, sát điểm và số đoạn đủ 15/15. Phân biệt dự báo, bám scan và QC. Không so chéo các mẫu số.
4. **Điều kiện mở rộng đề xuất** là không thay đổi mốc đã duyệt, không làm hỏng hộp đúng trong tập kiểm khóa trước và có lợi ích trên log mới. Nếu trượt, giữ chế độ nháp. Không có bằng chứng hiện tại bảo đảm an toàn trên mọi cảnh.
5. **Pilot người thật** so với Studio nền và CVAT trên cùng yêu cầu đầu ra, đảo thứ tự công cụ giữa người dùng. Đo số mốc, số lần chỉnh, số lần hoàn tác và tổng thời gian tới khi đạt QC. Bao gồm thời gian duyệt đề xuất sai. Chưa có số liệu tiết kiệm để công bố.
