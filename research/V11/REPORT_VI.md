# EgoFlow V11 · Phân đoạn nhiều khung và ước lượng hai đầu xe

**Dùng để gợi ý và kiểm tra ngoại tuyến.** Không cho tự ghi vào Studio. V11 bổ sung 9 hộp đạt trên bản sao V10 sau đối chiếu. Trong 74 vị trí V10 chưa sinh được hộp đạt, 6 có ứng viên đạt, 1 được chọn và giữ. 417 hộp đạt ban đầu giữ nguyên từng trường. Nội suy đúng toàn đoạn vẫn 1/71.

## Hai phép so sánh riêng

### Chọn hạng đầu tự động trên cùng dự đoán gốc V7

| Nhóm | V10 | V11 |
|---|---:|---:|
| Hộp xe đạt trên 706 vị trí đánh giá được | 330 | 341 |
| Hộp đúng ban đầu bị hỏng nếu thay toàn bộ | 22 | 20 |
| Xe chuyển động đạt trên 188 vị trí | 55 | 60 |
| Có ứng viên đạt trong nhóm 89 lỗi lịch sử | 15 | 10 |
| Hạng đầu đạt trong nhóm 89 | 5 | 2 |

709 vị trí có hộp xe, 706 có tham chiếu hợp lệ. Hai phương pháp dùng tập ứng viên khác nhau. V10 đã sinh 12.932 hộp, V11 sinh 8.476 tính cả gốc. Không quy toàn bộ khác biệt cho một thành phần. Trên nhóm 89, trung vị sai số đầu tệ hơn khi so V10 QC với hạng đầu V11 giảm từ 1,016 xuống 0,569 m, nhưng trên 188 lại tăng từ 0,051 lên 0,205 m. Không dùng hạng đầu để ghi đè.

### Bản sao sau kiểm tra, so với V10 QC

| Phép đo | V10 | V11 |
|---|---:|---:|
| Hộp đạt | 417/1.035 | 426/1.035 |
| Xe chuyển động | 89/188 | 91/188 |
| Phanh | 14/34 | 15/34 |
| Vào cua | 24/49 | 24/49 |
| Hai đầu sai không quá 30 cm trên 706 hộp xe | 521 | 525 |
| Cùng phép đo trên nhóm 74 | 20 | 21 |
| Đạt đủ 15 hộp giữa | 1/71 | 1/71 |

Phanh và cua có giao nhau. Khoảng cách đầu xe đo bằng sai số dọc trục của tâm hai mặt đầu so với hộp tham chiếu phần nhìn thấy. Không xác nhận chiều dài vật lý đầy đủ khi khuất.

Quy tắc đầu trong dry_run.json đề xuất 59 lần, làm trượt 2 hộp và thay 5 hộp vẫn đạt. Loại. results.txt và full.csv ghi thử nghiệm bị loại. Sau khi xem số đo, thử nhánh additive.json chỉ xét dự đoán chưa bị thay, giữ đủ điểm gốc, thêm ít nhất 20% điểm, không vướng ngưỡng nền ước lượng và tăng điểm xếp hạng. 32 đề xuất, 9 chuyển sang đạt, 23 vẫn sai trong đó 1 giảm IoU. Không đụng hộp đạt trong lần thử này. reviewed_copy.json chỉ giữ 9 thay đổi sau khi dùng đáp án kiểm chứng, before_after.csv là bảng cuối. Cột new_L và new_R là hạng đầu trước lọc. Muốn tính trên bản sao, chỉ lấy cột mới khi after lớn hơn before.

- Z35 F5 có sai số lớn hơn giữa hai đầu từ 1,035 xuống 0,020 m và IoU 0,143 lên 0,953.
- Z91 F32 từ 5,060 xuống 0,004 m và IoU 0,287 lên 0,892.
- Z35 F6 tăng IoU từ 0,232 lên 0,888 nhưng trượt chuẩn tổng hợp. Không giữ.

## Cách làm

[LabelFormer](https://proceedings.mlr.press/v229/yang23e.html) dùng ngữ cảnh toàn quỹ đạo. [DetZero](https://openaccess.thecvf.com/content/ICCV2023/papers/Ma_DetZero_Rethinking_Offboard_3D_Object_Detection_with_Long-term_Sequential_Point_ICCV_2023_paper.pdf) tách hình học, vị trí và độ tin cậy. V11 vận dụng các ý tưởng bằng hình học và mô hình cây. Không dùng trọng số hai bài.

1. Làm mượt quỹ đạo, ước lượng kích thước tìm kiếm từ phân vị 94% và kích thước tối thiểu theo lớp, bù tâm theo phía cảm biến nhìn thấy. Đây là giả định hình học, có thể lệch khi nhầm xe.
2. Đưa các scan có hộp và hai mốc vào hệ trục xe. Lưu hình dạng quan sát trong shapes.npz, ô 15 cm với một phiếu mỗi khung. Không phục hồi bề mặt ẩn. Dùng [SciPy cKDTree](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.cKDTree.html) trên điểm căn chỉnh của các khung khác để bỏ phiếu theo khoảng cách và thời gian. Thử kết nối hai chiều, nối mảng rời và mở riêng từng đầu. Fit chỉ bằng điểm hiện tại. Không lấy điểm từ RGB.
3. Xếp hạng ExtraTrees theo 8 lượt bỏ riêng từng log. Nhãn giữa đoạn của log đang chấm không vào huấn luyện lượt đó. Hai đầu vào vẫn dùng mốc tham chiếu. Quy tắc mở rộng đã được chọn sau khi xem kết quả mini. Chưa có holdout hoặc xác minh ID thủ công.
4. Giữ chuẩn V7 gồm sai tâm XYZ ≤0,30 m, yaw ≤5°, IoU xe ≥0,70, giao điểm ≥90% mỗi tập, hở biên tối đa 10 cm. Proxy nuScenes loại 10 cm đáy, tối thiểu 6 điểm và độ trải mỗi trục ≥8 cm. Không phải nhãn thật từng điểm. Chưa đo thời gian thao tác.

## Tái lập

Mở REVIEW.html xem ba mặt chiếu và hai hình chiếu tích lũy. Màu xanh là ứng viên trước kiểm tra. Đối chiếu với before_after.csv. 938 hộp được giữ cùng khóa trong 1.065 vị trí, không điền vị trí trống. Bài thử đầu có cảnh báo số học khi nhân ma trận mặt nạ trên máy này. verify.py đã kiểm lại giao điểm bằng số nguyên cho đủ 8.476 ứng viên và khớp. Đã kiểm SHA-256 các đầu vào xếp hạng, kết quả dự đoán và quy tắc.

Trong bản sao dự án có guide_v7, V9_cluster, V10, V11, env.sh, các phụ thuộc gốc và nuScenes mini, chạy từ guide_v7. ZIP không chứa dữ liệu nuScenes và các phiên bản trước. Lệnh ghi lại đầu ra V11.

```sh
bash ../V11/replay.sh
```
