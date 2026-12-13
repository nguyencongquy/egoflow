# V8 · Chấm chất lượng cuboid LiDAR và thử sửa có chọn lọc

**Quyết định** — Dùng điểm để ưu tiên kiểm tra. Tắt tự ghi. Chỉ bản sao offline có 12 thay đổi dựa trên tham chiếu. Không nhập vào Studio.

## Ba kết quả cần tách riêng

| Cách chọn | Đạt trên 188 | Cứu | Làm hỏng |
|---|---:|---:|---:|
| V7 gốc | 46 | — | — |
| Luôn chọn điểm cao hơn | 44 | 12 | 14 |
| Ngưỡng bảo thủ | 46 | 0 | 0 |
| Mô hình so cặp | 46 | 0 | 0 |
| Bản sao có tra tham chiếu | 58 | 12 | 0 |
| Trần nếu biết đáp án và bỏ kiểm nền | 65 | 19 | 0 |

18 xe chuyển động, 261 vị trí có tham chiếu, 188 đã có hộp và 73 trống. Không tính chỗ trống là hộp đã sửa. Mô hình so cặp đề nghị đổi Z66 F15 sang align nhưng vẫn trượt. Ngưỡng bảo thủ không đổi hộp nào. Không mô hình tự động nào chứng minh khả năng tăng số đạt an toàn trên nhóm này.

Đọc lại 938 hộp đã lưu trên 71 đoạn cách 16 bước. Trong 1.065 vị trí giữa mốc, 1.035 chấm được, 922 vừa có hộp vừa chấm được. Đạt 357 → 369 trên 1.035. Giữ nguyên hình học toàn bộ 357 hộp đã đạt. Đúng toàn đoạn 1 → 1 trên 71. Nhóm phanh 6 → 9 trên 34, vào cua 14 → 16 trên 49, có thể giao nhau. Các thay đổi này đều có tra tham chiếu.

## Vì sao còn sai

Đo khe hở từ chính điểm trong hộp cho kết quả cỡ 4–8 mm ở cả hai nhóm. Hộp có thể ôm rất sát một phần xe hoặc nhầm cụm. Bộ chấm dùng thêm điểm ngoài biên, nền, biến thiên yaw, nhất quán theo thời gian và hai hướng. Kiểm tra log luân phiên bằng LeaveOneGroupOut trên 8 log. ExtraTrees học nhãn đạt tổng hợp từ các log còn lại. Điểm rủi ro là 1 trừ điểm mô hình, chưa hiệu chuẩn thành xác suất. ROC AUC 0,757 và AP lỗi 0,894 với tỷ lệ lỗi nền 75,5%. Top 38 có 35 sai và 3 đúng, chỉ tìm được 35/142 lỗi. Tái chạy predict_quality.py chỉ đọc đặc trưng và khóa định danh cho ra cùng điểm trên 188 hộp.

Trong 142 lỗi, 123 thiếu hẳn phương án đạt. 7 có phương án đạt nhưng bị giữ lại vì kiểm tra mặt đường hoặc vật thể bên cạnh. 12 được chọn gồm 4 bidir, 4 strip, 3 grow và 1 ends. Ưu tiên tiếp theo là xác định điểm thuộc đúng xe ở 123 ca, đo tỷ lệ có ít nhất một ứng viên đạt trước khi xếp hạng. Không nới ngưỡng tự sửa để đạt chỉ tiêu.

## Điều kiện và giới hạn

Hai mốc tham chiếu cùng scan LiDAR, không suy hình học từ RGB. Xe đạt nếu sai tâm XYZ ≤ 0,30 m, yaw ≤ 5°, IoU 3D ≥ 0,70, điểm chung chiếm ≥ 90% mỗi tập và khe lớn nhất giữa điểm chung với sáu mặt hộp ≤ 10 cm. Nhánh sửa offline khóa hộp đạt trước, thử ứng viên theo thứ tự điểm, yêu cầu có mặt nền ước lượng, không có điểm cách nền ≤ 8 cm trong hộp và không lẫn điểm trong hộp tham chiếu vật khác gần đó.

Tham chiếu xe lấy từ điểm trong hộp nuScenes bỏ 10 cm đáy, tối thiểu 6 điểm, độ trải mỗi trục ít nhất 8 cm, yaw theo nhãn gốc. Đây là xấp xỉ, chưa xác nhận ID và từng điểm bằng người thật. Mini đã dùng phát triển. Giữ nguyên 357 hộp là kết quả đối chiếu trên bộ này. Không có bảo đảm tương tự trên dữ liệu mới. Không đo thời gian người dùng.

## Nguồn và phần áp dụng

- [CenterPoint, CVPR 2021](https://openaccess.thecvf.com/content/CVPR2021/papers/Yin_Center-Based_3D_Object_Detection_and_Tracking_CVPR_2021_paper.pdf) gợi ý chấm lại vùng mặt hộp sau khi sinh ứng viên.
- [3DIoUMatch, CVPR 2021](https://openaccess.thecvf.com/content/CVPR2021/supplemental/Wang_3DIoUMatch_Leveraging_IoU_CVPR_2021_supplemental.pdf) gợi ý lọc theo chất lượng định vị. Không dùng trọng số hai bài.
- Dùng trực tiếp [ExtraTreesClassifier](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.ExtraTreesClassifier.html) và [LeaveOneGroupOut](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.LeaveOneGroupOut.html).

## Đọc và chạy lại

Mở REVIEW.html để bật tắt hộp gốc, bản sao và tham chiếu. qc188.csv chứa đối chiếu. remaining.csv chứa 130 lỗi. patch.json lưu từng thay đổi. offline_long.json là bản sao hình học theo tọa độ global, không dùng để nhập thẳng vào Studio. validated.txt ghi kết quả đọc lại.

Trong thư mục này, dùng Python với scikit-learn tương thích và chỉ dùng mô hình joblib tin cậy. Chạy python predict_quality.py để tạo review_queue.csv. Dựng lại toàn bộ cần dự án gốc, guide_v7, V8_motion cùng dữ liệu nuScenes cục bộ. Chạy trên bản sao vì các lệnh sau tái tạo đầu ra.

```sh
cd guide_v7
source env.sh
for g in 0 X Z; do py -c "exec(open('../V8_quality/extract.py').read())" "$g"; done
(cd ../V8_quality && py rank.py && py paired_model.py && py predict_quality.py)
for script in offline view validate; do py -c "exec(open('../V8_quality/$script.py').read())"; done
```
