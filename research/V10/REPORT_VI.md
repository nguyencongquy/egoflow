# EgoFlow V10 · Tìm nguyên nhân mất bám và chọn hộp LiDAR

**Chỉ dùng đề xuất ngoại tuyến.** Không tự ghi nhãn. 2 trong 89 lỗi đích chuyển sang đạt. Tổng 19 hộp được cứu trong 1.035 vị trí có thể chấm. Bản sao sau đối chiếu giữ chính xác hình học 398 hộp đạt sẵn. Số đoạn đạt toàn bộ vẫn là 1/71.

## Đọc đúng ba phép thử

1. **Sinh ứng viên.** V9 chưa có phương án đạt ở 89 vị trí thuộc 16 xe. V10 giữ tập ứng viên cũ ở nhóm này, thêm quỹ đạo làm mượt hai đầu, vùng tìm kiếm bù phần bề mặt bị khuất, cắt điểm cực trị cô lập và fit theo các hướng quanh góc đã làm mượt. 15/89 xuất hiện ứng viên đạt. 74/89 vẫn thiếu. Trần 15 là kết quả tra đáp án sau khi sinh hộp.
2. **Xếp hạng.** ExtraTrees có 140 cây, học từ log khác, không dùng nhãn giữa đoạn của log đang dự đoán. Trong 15, 5 đứng đầu đúng và 10 chọn nhầm. Nếu luôn chọn hạng nhất trên 188 hộp gốc V7, cứu 18 và phá 9, đạt 55 thay vì 46. Trên 706 hộp xe chấm được từ 709 dự đoán gốc, cứu 77 và phá 22. Bác bỏ thay hàng loạt. Cổng điểm bảo thủ ban đầu cứu 3/706, không phá hộp đạt, cứu 0/89.
3. **Đề xuất giới hạn và QC.** Sau khi xem kết quả, thử thêm điều kiện giữ ≥98% điểm cũ, tăng ≥20% số điểm, có căn cứ nền và lệch hướng ≤5°. Nhánh cua thử giữ gần như nguyên tập điểm khi góc hai mốc lệch trên 30°. Đây là phép thử thăm dò đã dùng mini để phát triển. Từ 55 đề xuất, chặn 4 do hình học đầu vào đã đổi so với V7. So với V9 QC, còn 51 đề xuất gồm 19 trượt → đạt, 27 vẫn trượt và 5 đạt → đạt. Hai trong năm giảm IoU. Chỉ bản sao reviewed_copy.json dùng đáp án để giữ 19 thay đổi trượt → đạt, loại toàn bộ thay đổi khác. Không có bảo đảm cho log mới. Không lấy kết quả QC làm khả năng tự vận hành.

| Tập | V9 QC | V10 sau đối chiếu |
|---|---:|---:|
| 89 lỗi đích | 0 | 2 |
| Xe chuyển động | 87/188 | 89/188 |
| Phanh | 13/34 | 14/34 |
| Vào cua | 22/49 | 24/49 |
| Toàn bộ vị trí chấm được | 398/1.035 | 417/1.035 |
| Toàn đoạn | 1/71 | 1/71 |

Nhóm phanh và cua giao nhau. Không điền khung trống, giữ 938 hộp trong 1.065 vị trí. 17/19 hộp cứu nằm ngoài nhóm 188. Hai ca đích là X10 F13 và Z99 F7. X10 F13 đạt nhờ điều kiện khít điểm dù lỗi tâm từ 0,096 lên 0,120 m, yaw từ 0,028° lên 3,268° và IoU từ 0,881 xuống 0,856. Z99 F7 giảm lỗi yaw từ 5,899° xuống 2,116° nhưng IoU từ 0,753 xuống 0,746. Cả hai cần xem lại trước demo. Không gọi đây là cải thiện đồng đều.

## Chẩn đoán 89 vị trí

72 vị trí thuộc chuỗi ít nhất hai lỗi liên tiếp. Có 38 cụm lỗi tính cả lỗi đơn. So sáu biên theo hệ trục hộp gốc, sai lệch lớn nhất ở chiều dài 62 lần, chiều rộng 14 và chiều cao 13. Đây là sai biên quan sát, chưa chứng minh đổi ID.

Thí nghiệm thay một yếu tố tại một thời điểm, chỉ dùng để chẩn đoán, không đưa vào mô hình. Giữ góc cũ và dùng đúng tập điểm tham chiếu rồi fit lại cứu 72/89. Chỉ sửa hướng và fit lại trên điểm cũ cứu 4/89. Chỉ thêm điểm bị bỏ sót cứu 30, chỉ loại điểm thừa cứu 13. Các tập này giao nhau. Thay cả hai đạt 89/89 theo cách tạo tham chiếu. Z101 còn 11 lỗi với trung vị 194 điểm tham chiếu, không hộp nào có phương án đạt. Nên kiểm tra hai đầu xe theo thời gian, truy ra các hàng điểm ngoài biên, trước khi thử bộ xếp hạng khác.

## Nguồn và triển khai

[Auto4D](https://arxiv.org/abs/2101.06586) gợi ý tách kích thước và quỹ đạo. [LiDAR-SOT](https://github.com/tusen-ai/LiDAR_SOT) gợi ý kết hợp hình dạng và chuyển động. V10 dùng kích thước ổn định làm vùng tìm kiếm, giữ kích thước đầu ra theo điểm hiện tại. Dùng trực tiếp [SciPy least_squares](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html) với soft_l1 để giảm ảnh hưởng bước nhảy, [ExtraTreesClassifier](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.ExtraTreesClassifier.html) và [LeaveOneGroupOut](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.LeaveOneGroupOut.html). Không dùng trọng số các bài, không suy hình học từ RGB.

Hai đầu mốc lấy từ proxy nuScenes. Mặt giữa được dự đoán bằng LiDAR, mốc đầu cuối và bản nháp V7. Nhóm 188 được xác định từ nghiên cứu V8, có thêm ứng viên V9 lưu sẵn, các xe khác không có phần này. Cohort không đồng nhất. Chia 8 log để huấn luyện chéo, lưu điểm trước chấm. Ngưỡng phụ được phát triển sau khi xem số đo. Chưa có holdout độc lập. Đây là mô phỏng hai mốc tham chiếu, chưa phải hai mốc do người dùng vẽ. Proxy là điểm trong hộp nuScenes trừ 10 cm đáy, tối thiểu 6 điểm, độ trải mỗi trục ≥8 cm. Chưa có ground truth từng điểm và ID do người kiểm. Giữ bộ chấm V7 gồm tâm XYZ ≤0,30 m, yaw ≤5°, IoU xe ≥0,70, giao điểm ≥90% mỗi tập và hở biên tối đa 10 cm. Không suy ra mức tiết kiệm thao tác.

## Dữ liệu

REVIEW.html hiển thị ứng viên hạng nhất, kể cả ứng viên bị chặn. counterfactual.csv chứa 89 chẩn đoán. picks.csv ghi dự đoán chéo. dry_run.json là 51 đề xuất, không nhập vào Studio. full.csv chấm từng vị trí trước và sau đề xuất. reviewed_copy.json là bản sao sau kiểm chứng, không dùng làm nhãn chuẩn.

Chạy từ guide_v7 trên bản sao có đủ dự án gốc, dữ liệu nuScenes mini, env.sh, V9_cluster và V10. ZIP không chứa dữ liệu gốc. Lệnh ghi lại kết quả trong V10.

```sh
bash ../V10/replay.sh
```
