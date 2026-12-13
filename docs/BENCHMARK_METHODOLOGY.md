# Dữ liệu dashboard | Cách tính và tái tạo

Chạy từ gốc repo bằng Python 3.10+ và thư viện chuẩn. Lệnh đầu tạo lại sáu JSON từ bảng lưu sẵn. Lệnh thứ hai chỉ kiểm tra. Cả hai đều chạy ngoại tuyến, không cần SQLite hay dữ liệu camera.

```sh
python3 -B scripts/build_dashboard_data.py
python3 -B scripts/build_dashboard_data.py --check
python3 -B -m unittest discover -s tests -p 'test_dashboard_data.py'
```

## Các trường dùng trong giao diện

| Tệp | Cách đọc |
|---|---|
| [overview](../dashboard-data/overview.json) | Ba nhóm QC, X, Z có 8 + 52 + 123 track. 183 track trong danh sách, 182 có kết quả chấm. Z38 không có tham chiếu hợp lệ. |
| [algorithm-comparison](../dashboard-data/algorithm-comparison.json) | total là số vị trí, valid là số chấm được. v6 và v7_trial là số đạt. rescued và broken đếm chuyển trạng thái trên cùng vị trí. |
| [demo-cases](../dashboard-data/demo-cases.json) | a, b là đầu cuối cửa sổ demo, bao gồm cả hai đầu. outside_inclusive ghi khoảng vắng. windows tách từng phép thử. |
| [per-frame-results](../dashboard-data/per-frame-results.json) | Chỉ tám ca QC cho I, P, T. Khóa gồm case, task, left, right, frame. center tính bằng mét, yaw bằng độ, iou theo thang 0–1. null là không có số đo. |
| [ground-segmentation](../dashboard-data/ground-segmentation.json) | road dùng mẫu số road_available. neighbor dùng paired. ground_only_pass dùng valid của phép thử tương ứng trong algorithm-comparison. |
| [research-limitations](../dashboard-data/research-limitations.json) | n là tổng số đoạn đủ điều kiện đầu vào, fully_scored là số có đủ tham chiếu. reference_assisted_qc chỉ dùng cho biểu đồ có QC. |

Mã phép thử trong [paired.csv](../research/guide_v7/paired.csv) gồm clean (mốc sạch), noise (fit nhiễu mô phỏng), gross (lệch ngang 2 m), I (nội suy chính), Inoise (hai đầu nhiễu), L (16 bước), P (dự báo +1 đến +4 sau hai mốc), T (bám +1 với scan mới). Không cộng gộp các hàng vì có lặp vật thể. A là V6, B là V7 thử. Riêng I và L dùng C để tách phần lọc nền.

## Quy tắc chấm

[Hình học](../research/helpers/geometry.py) yêu cầu lệch tâm XYZ ≤ 0,30 m, yaw ≤ 5°, IoU 3D ≥ 0,70 cho ô tô hoặc ≥ 0,50 cho người đi bộ, xe đạp và xe máy. [Độ sát điểm](../research/guide_v7/inputs.py) yêu cầu giao điểm khác rỗng, chứa ít nhất 90% mỗi tập và khoảng hở từng mặt ≤ 10 cm. Phải đạt cả hai tiêu chí.

Thiếu tham chiếu thì loại khỏi mẫu số theo khung và ghi pass=null. Có tham chiếu nhưng thiếu dự đoán tính trượt. Đạt toàn đoạn cần mọi khung giữa có tham chiếu và đạt. P chỉ chấm liên tục trên cửa sổ có đủ bốn bước. I và L dùng hai mốc biết trước. P và T dùng hai mốc lịch sử.

[flags.csv](../research/guide_v7/flags.csv) là đầu ra lưu từ [risks.py](../research/guide_v7/risks.py) của lượt V7, ghép theo case, i, task và arm. Cờ nền ghi nhận ít nhất một điểm cách mặt đường ước lượng ≤ 8 cm. Cờ lân cận ghi nhận điểm trong hộp tham chiếu khác. Hai cờ chỉ báo nguy cơ. Ước lượng nền khi chấm và khi fit dùng chung hàm trên vùng khác nhau.

[Bảng kiểm toán](../research/Audit_before_V12/frames.csv) cung cấp kết quả sau QC. Tập Z đã được quan sát trong nghiên cứu trước. 175 track ngoài bộ QC dùng tham chiếu suy từ điểm trong hộp nuScenes. Chưa có holdout độc lập. Lệnh tái tạo chỉ tổng hợp kết quả đã lưu.
