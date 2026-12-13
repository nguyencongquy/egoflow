# Bàn giao nghiên cứu LiDAR V8–V11

Đọc [tổng hợp có thể kiểm lại](v8_v11_metrics.json) trước khi lấy số liệu cho dashboard. Mở các trang HTML bằng trình duyệt sau khi clone. Đây là dữ liệu nghiên cứu hồi cứu trên nuScenes mini. Studio không đọc các nhãn kết quả để suy luận.

## Tìm mã, bảng và trang xem theo phiên bản

| Nhánh | Điểm bắt đầu | Kết quả lưu sẵn | Xem ngoại tuyến |
|---|---|---|---|
| Chẩn đoán 16 bước | [V8 research](V8_research/RESEARCH_VI.md) | [71 đoạn](V8_research/segments.csv) | [Chi tiết từng đoạn](V8_research/71_SEGMENTS.html) |
| Bám hai chiều | [V8 motion](V8_motion/REPORT_VI.md) · [bidir](V8_motion/bidir.py) | [Bù khung trống](V8_motion/audit.csv) | [Chuyển động](V8_motion/REVIEW.html) |
| Xếp hạng chất lượng | [V8 quality](V8_quality/REPORT_VI.md) · [rank](V8_quality/rank.py) | [Hàng đợi](V8_quality/review_queue.csv) | [188 hộp](V8_quality/REVIEW.html) |
| Tách cụm và fit biên | [V9](V9_cluster/REPORT_VI.md) · [cluster9](V9_cluster/cluster9.py) | [Ứng viên](V9_cluster/bank.json) · [thử tự chọn](V9_cluster/ab.csv) | [Phân cụm](V9_cluster/REVIEW.html) |
| Quỹ đạo và chọn hộp | [V10](V10/REPORT_VI.md) · [select10](V10/select10.py) | [Ứng viên](V10/boxes.json) · [tự chọn](V10/benchmark.csv) · [QC](V10/full.csv) | [V10](V10/REVIEW.html) |
| Tích lũy hình dạng và hai đầu xe | [V11](V11/REPORT_VI.md) · [temporal](V11/temporal.py) | [Ứng viên](V11/boxes.json) · [hình dạng](V11/shapes.npz) · [bảng cuối](V11/before_after.csv) | [V11](V11/REVIEW.html) |

## Chọn đúng số liệu

| So cùng dự đoán ban đầu | Trước | Sau | Cứu | Làm hỏng |
|---|---:|---:|---:|---:|
| V8 motion chỉ bù thiếu sau lọc | 357/1.035 | 364/1.035 | 7 | 0 |
| V8 quality chọn điểm cao trên xe chuyển động đã có hộp | 46/188 | 44/188 | 12 | 14 |
| V9 chọn theo điểm trên nhóm 188 | 46/188 | 53/188 | 20 | 13 |
| V10 chọn hạng đầu trên xe có hộp | 275/706 | 330/706 | 77 | 22 |
| V11 chọn hạng đầu trên cùng 706 vị trí | 275/706 | 341/706 | 86 | 20 |

Các số cứu và làm hỏng so với đầu vào gốc. Không cộng dồn các hàng. V11 tăng ròng 66 hộp so với V7 và hơn V10 11 hộp. Hai bộ ứng viên khác nhau. Xếp hạng được đánh giá bằng cách lần lượt giữ riêng từng log. Mini đã dùng trong phát triển.

**Chấm bản sao sau QC có đối chiếu đáp án.** Trên 1.035 vị trí có tham chiếu, V7 đạt 357, V8 quality 369, V9 398, V10 417 và V11 426. Cả năm đều chỉ đạt trọn 1/71 đoạn. 30 vị trí thiếu tham chiếu. Tám ca demo QC nằm ngoài 71 đoạn này. Xem [kiểm toán](Audit_before_V12/AUDIT_VI.md).

**Lưu ý V11.** full.csv và results.txt giữ thử nghiệm đã loại. Dùng before_after.csv để lấy cột original và top cho xếp hạng tự động, before và after cho bản sao QC. Nhánh additive đưa 32 đề xuất, 9 đạt thêm và 23 vẫn sai. Chỉ reviewed_copy.json mới giữ riêng 9 thay đổi đã đối chiếu. Không dùng file đó làm đầu vào dự báo.

## Kiểm tra từ gốc repo

Khi dựng lại 16 mô hình V8 trên Windows với Python 3.12, cách chọn `aggressive` đạt 43/188 thay vì 44/188 trong bảng lưu. Ba khóa đổi kết quả là X10 F10 (trượt → đạt), Z35 F10 và Z43 F12 (đạt → trượt). Hiện tượng lặp lại với scikit-learn 1.9.0 và 1.10.0. Chưa xác định nguyên nhân. Giữ riêng đầu ra tái huấn luyện để đối chiếu. `check_v8_v11.py` xác minh bảng lịch sử và chấp nhận CRLF của Git trên Windows cho mã Python và JSON.

Chạy Python 3.11–3.13. Lệnh đầu chỉ cần thư viện chuẩn, kiểm hash lịch sử, khóa từng cặp, số đoạn và bảng tổng hợp. Thêm --write khi chủ động tái tạo JSON.

```bash
python3 scripts/check_v8_v11.py
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r research/requirements.txt
python scripts/rebuild_v8_models.py artifacts/v8-local
```

Lệnh cuối huấn luyện lại 8 mô hình chất lượng và 8 mô hình so cặp từ các bảng 0, X, Z vào thư mục mới. Các bản joblib phụ thuộc phiên bản thư viện và thuộc danh sách loại khỏi Git. Chạy lại có thể khác số thập phân. Không ghi đè bảng lưu sẵn. Để dựng lại từ cảm biến, xem [môi trường nghiên cứu](README.md) và chạy các bước lịch sử trên bản sao riêng với nuScenes mini. Bộ kiểm tra trên không chạy lại toàn bộ đường xử lý cảm biến.

Đợt bàn giao bổ sung 67 tệp kết quả vào 98 tệp có sẵn trong sáu thư mục. Các tệp đo tiến trình của máy, log, ZIP lặp, môi trường, SQLite và dữ liệu cảm biến gốc không thuộc gói này. Sáu trang xem chứa hình minh họa từ dữ liệu nghiên cứu. Tuân thủ [điều khoản dữ liệu](../docs/attribution.md).
