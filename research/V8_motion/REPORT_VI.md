# Nghiên cứu V8 • Bám hai chiều khi xe đổi tốc và vào cua

**Chưa đưa vào Studio.** Chỉ dùng hai mốc cách 16 bước và các scan LiDAR trong đoạn. Không thêm mốc, không dùng ảnh RGB. V7 là đối chứng đã lưu. Không trộn kết quả nghiên cứu xe tĩnh với bài này. REVIEW.html hiển thị 25 nháp bổ sung ở nhóm chuyển động và đánh dấu 9 nháp qua bộ lọc cuối. Màu cam chỉ điểm trong hộp, không chứng minh đúng ID.

## Thiết kế

71 đoạn, 1.065 vị trí, 1.035 có tham chiếu. Chia nhóm hồi cứu sau suy luận bằng tâm và góc gốc nuScenes. Xe chuyển động khi độ dịch XY lớn nhất từ đầu >0,5 m. 18 đoạn xe, 261 khung chấm được trong 270 vị trí. Trong đó có 5 xe dịch dưới 1 m, dễ nhầm chuyển động với nhiễu. Nhóm giảm tốc có mức giảm ≥2 m/s từ một vận tốc trước đó cách ít nhất ba bước, vận tốc tính theo timestamp và lọc trung vị ba mẫu. Không có tín hiệu bàn đạp phanh. Nhóm cua có biên độ yaw đã bỏ bước nhảy 360° ≥15°. Một đoạn thuộc cả hai nhóm. Ngưỡng là quy ước phân tích.

Mốc và tham chiếu là biên điểm trong hộp nuScenes sau khi bỏ lớp 10 cm sát đáy, giữ hướng nhãn gốc. Chỉ dùng nhãn giữa để chấm và phân nhóm. Điều kiện đạt gồm sai số tâm XYZ ≤0,30 m, yaw ≤5°, IoU 3D ≥0,70 cho ô tô, giao điểm ≥90% mỗi tập và hở từng mặt ≤10 cm trên điểm chung. Thiếu tham chiếu tách riêng. Đạt đủ 15 vị trí mới tính trọn đoạn. Không có nhãn điểm độc lập, xác minh danh tính thủ công hay đo thời gian người dùng.

## Phương pháp và nguồn

- [CTRL, ICCV 2023](https://openaccess.thecvf.com/content/ICCV2023/papers/Fan_Once_Detected_Never_Lost_Surpassing_Human_Performance_in_Offline_LiDAR_ICCV_2023_paper.pdf) gợi ý bám hai chiều và tinh chỉnh cả track. Nhánh thử dùng chung tập ứng viên, giải hai chiều trên đồ thị có ràng buộc hai đầu. Hai chiều có tương quan cao. Đồng ý không chứng minh đúng xe.
- [ICP-Flow](https://arxiv.org/abs/2402.17351) gợi ý tách cụm và khai thác chuyển động giữa scan. Dùng trực tiếp [SciPy cKDTree](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.cKDTree.query.html) và [scikit-learn DBSCAN](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.DBSCAN.html) để đo lân cận hai phía và gom cụm. Không chạy mô hình ICP-Flow hay CTRL. [SimpleTrack](https://github.com/tusen-ai/SimpleTrack/blob/main/docs/config.md) là tham khảo cho việc tách mô hình chuyển động khỏi liên kết ứng viên.
- Tạo hành lang theo hình học đầu cuối. Tách nền và đối chiếu độ dịch với hai scan kề. Đề xuất hướng theo trục thân xe. Tối ưu đường có chi phí thay đổi tốc độ, hướng, hình dạng, gia tốc và phạt bỏ quan sát. Cho bỏ qua tối đa 3 khung giữa hai nút. Nhánh cơ bản chỉ kích hoạt khi tâm hai mốc cách ít nhất 4 m. Chạy thứ tự thuận và nghịch đều có hai mốc, không phải dự báo nhân quả.
- Nhánh xe dài gần thẳng dùng dải dọc thân xe, thử nhiều độ lệch ngang và vị trí dọc. Giải tiến độ cho phép dừng và phạt đi lùi. Hai hướng phải khớp trong 0,8 m. Chỉ dùng kích thước lớp để giới hạn tìm kiếm, đầu ra đo bằng điểm hiện tại. Cách này vẫn có thể gom nhầm điểm nền và xe cạnh.
- Lọc cuối được chọn sau khi xem lỗi trên mini. Chỉ điền vị trí V7 chưa có hộp, cần hình dạng đủ rõ, ≥50 điểm và một nháp liền kề có hướng lệch <15°, tâm cách <8 m. Đây là ngưỡng thử nghiệm, dễ bỏ qua xe nhanh hoặc xa. Kiểm bằng assert mọi hộp có sẵn giữ nguyên đối tượng hình học. Không suy ra khả năng tự sửa các hộp V7 sai.

## Số hộp đạt

| Nhóm | V7 | Hai chiều, chỉ bù thiếu | Thêm dải và lọc kích thước | Lọc cuối |
|---|---:|---:|---:|---:|
| 71 đoạn /1.035 |357|366|371|364|
| Xe chuyển động /261 |46|55|59|53|
| Giảm tốc /58 |6|6|13|8|
| Vào cua /86 |14|20|20|19|
| Cả hai /15 |6|6|6|6|

Đối chứng cho phép thay hộp đạt 54/261 nhưng phá 7 hộp cũ. Một chiều dùng chung tập ứng viên và đầy đủ hai mốc cũng đạt 55/261 khi chỉ bù thiếu. Chưa có bằng chứng lợi ích riêng của việc chạy ngược. Nhánh dải kết hợp sinh 25 nháp chuyển động, 13 đạt, 10 sai, 2 chưa chấm được. Nhánh lọc cuối giữ 9, trong đó 7 đạt và 2 sai. Không tăng số đoạn trọn vẹn, vẫn 0/18 xe chuyển động và 1/71 toàn tập. Toàn bộ 7 hộp cứu được ở scene-1094. Bốn nháp có điểm cách mặt đường ước lượng ≤8 cm. Đây là cờ cần xem lại, chưa chắc lẫn nền.

- Z94 bus giảm tốc đạt thêm F13–F14. F13 có 6 điểm gần nền, F14 có 5. Nhánh dải xác định được nhiều ứng viên hơn nhưng chưa chọn ổn định khi thân xe lộ từng phần.
- Z96 xe cua đạt thêm F6, F7, F9, F10, F12. F8 và F11 đạt hình học nhưng sai độ sát điểm. F6, F7 có cờ nền.
- Z99 vừa giảm tốc vừa cua giữ 6/15. Có 14 hộp V7, chỉ 1 vị trí trống, nên bù trống đơn thuần không thể đưa đoạn này qua 7/15. Toàn nhóm chuyển động V7 đã có 188 hộp ở 261 khung chấm được, 142 hộp trong đó trượt. Dù lấp đúng cả 73 khoảng trống cũng chỉ đạt tối đa 119/261. Đây là giới hạn cứng khi giữ nguyên mọi hộp.

## Kiểm tra ngoài cửa sổ gốc

Chốt mã trước khi chạy transfer.py. Chọn cửa sổ đầu tiên đủ hai đầu, không trùng khoảng cũ của cùng ID. Trong 34 ID cũ có cửa sổ khác, 13 đủ mốc, 8 đi vào tính toán sau điều kiện kích hoạt. 118 vị trí chấm được, 24 → 25, chỉ 1/4 nháp thêm đạt. Trong 106 ID xe ngoài danh sách 183, 11 đủ hai mốc và 1 đi vào tính toán, chỉ có 6 vị trí chấm được. Không sinh nháp mới. Không gộp cửa sổ phụ vào kết quả chính. Tất cả vẫn từ mini.

## Quyết định

Giữ V7. Chưa tự động chèn nháp. Nếu thử tiếp, tách đánh giá hai loại vị trí. Với khung trống cần tăng độ chính xác nháp và kiểm nền. Với hộp có sẵn cần so đề xuất thay thế song song, giữ bản cũ cho tới khi xác minh bằng nhãn điểm riêng và người duyệt. Đánh giá trên log mới, không dùng ID cụ thể làm quy tắc. Chỉ nâng cấp sau khi số đoạn trọn vẹn tăng và số hộp đúng bị phá vẫn bằng 0.

## Tái lập

Từ thư mục guide_v7 cạnh V8_motion, dùng môi trường dự án có SciPy 1.16.3, scikit-learn 1.9.0, dữ liệu mini và tệp benchmark V7 gốc. Chạy trên bản sao nếu muốn giữ các kết quả nghiên cứu.

```bash
source env.sh
shasum -a 256 -c ../V8_motion/transfer.lock
for script in test test_strip replay transfer visual; do py -c "exec(open('../V8_motion/$script.py').read())"; done
cd ../V8_motion
py stats.py
py summary.py
```

audit.csv dùng base cho V7, free cho phép thay, first cho hướng thuận bù thiếu, safe cho đồng thuận cơ bản, after cho nhánh dải kết hợp, release cho bộ lọc cuối ngoại tuyến. release chỉ là tên cột. extra là nháp qua lọc cuối. Không có nhánh nào phát hành. second.json chứa hình học ứng viên trước lọc cuối. Không kèm dữ liệu gốc trong ZIP.
