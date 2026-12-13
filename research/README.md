# Nghiên cứu EgoFlow

[Bàn giao V8–V11, sáu trang review và cách kiểm số liệu](V8_V11_VI.md)

Điểm bắt đầu là [kiểm toán trước V12](Audit_before_V12/AUDIT_VI.md). Mở `Audit_before_V12/AUDIT.html` từ bản clone trên máy để xem từng frame. GitHub chỉ hiển thị mã HTML. Chạy `python3 scripts/check_snapshot.py` từ gốc dự án để kiểm tra các tổng số mà không cần nuScenes.

| Thư mục | Nội dung |
|---|---|
| [history](history) | Mã và tài liệu chọn lọc từ các đợt nội suy, Adaptive, Viterbi, forward prediction, phản hồi và pilot |
| [labels](labels), [yaw_qc](yaw_qc), [frame_qc](frame_qc) | Công cụ gán nhãn, đo góc và kiểm tra khung |
| [guide_v7](guide_v7) | Mốc đối chứng, dữ liệu từng khung, bộ chấm và kết quả X/Z |
| [V8_motion](V8_motion), [V8_quality](V8_quality) | Chuyển động và xếp hạng cuboid |
| [V9_cluster](V9_cluster) | Phân cụm và tạo ứng viên |
| [V10](V10), [V11](V11) | Ước lượng quỹ đạo, bằng chứng từ nhiều khung, nhãn sau kiểm chứng |
| [variants](variants) | Phần khác biệt của các bản Studio so với gốc repo. Mỗi thư mục chứa tệp thay thế theo đường dẫn tương đối và danh sách tệp thiếu trong removed.txt |

## Tái lập kiểm toán

Dùng Python 3.11–3.13 trên macOS hoặc Linux. Đặt nuScenes mini đầy đủ tại `data/nuscenes-mini` hoặc đặt biến `NUSCENES_ROOT` bằng đường dẫn tuyệt đối. Từ gốc bản clone, dùng bản sao nếu cần giữ nguyên CSV ban đầu.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r research/requirements.txt
make audit PYTHON=python
```

Lệnh chạy lại kiểm toán, tạo bảng và HTML từ đầu ra đã lưu, không huấn luyện lại toàn bộ các đời mô hình. Dữ liệu gốc, phiên SQLite, thư viện cài sẵn, mô hình joblib, file cảm biến gốc và checkpoint không đóng gói trong Git. Các thư mục lịch sử giữ cách gọi của từng thí nghiệm, có thể cần dữ liệu hoặc đường dẫn riêng. Không chạy hàng loạt launcher lịch sử lên Studio đang dùng. Những hướng dẫn cũ có nhắc tên ZIP, demo hoặc snapshot chỉ tồn tại trên máy nghiên cứu.

## Nguồn

G05 · N1-02B, từ [dự án nền](https://github.com/phonghoang30082004/G05-T039-N1-02B-Propagate-cuboid-3D-qua-frame-bang-ego-pose). Các bảng và hộp thực nghiệm được tính từ nuScenes mini. Xem [ghi nhận nguồn](../docs/attribution.md). Mã trong research không được nhập vào runtime của Studio.
