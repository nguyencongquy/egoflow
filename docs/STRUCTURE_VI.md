# Cấu trúc và bảo trì EgoFlow

[Backend](../backend/README.md) chứa gói Python và hai mô hình. [Frontend](../frontend/README.md) chứa toàn bộ giao diện. Cài backend bằng `uv sync --project backend` hoặc `python -m pip install -e ./backend` trong môi trường Python riêng.

## Tìm mã theo công việc

| Công việc | Điểm bắt đầu | Kiểm thử |
|---|---|---|
| Khởi động, cấu hình, HTTP | [cli.py](../backend/n1_02b/cli.py), [config.py](../backend/n1_02b/config.py), [server.py](../backend/n1_02b/server.py) | [studio](../tests/studio) |
| Lưu mốc, xóa hộp, hoàn tác, duyệt và phát hành | [service.py](../backend/n1_02b/service.py), [store.py](../backend/n1_02b/store.py) | [studio](../tests/studio) |
| Tọa độ, nội suy, ngoại suy, vòng đời track | [contract.py](../backend/n1_02b/contract.py), [propagate.py](../backend/n1_02b/propagate.py), [motion_adapters.py](../backend/n1_02b/motion_adapters.py), [track_lifecycle.py](../backend/n1_02b/track_lifecycle.py) | [motion](../tests/motion) |
| Nhập nuScenes, detector, phân loại và định dạng xuất | [nuscenes_mini.py](../backend/n1_02b/nuscenes_mini.py), [detection_ingest.py](../backend/n1_02b/detection_ingest.py), [taxonomy.py](../backend/n1_02b/taxonomy.py), [io_formats.py](../backend/n1_02b/io_formats.py) | [ingest](../tests/ingest) và [studio](../tests/studio) |
| Đối chiếu dự đoán với tham chiếu | [research_compare.py](../backend/n1_02b/research_compare.py), [independent_scorer.py](../backend/n1_02b/independent_scorer.py) | [evaluation](../tests/evaluation) |
| Hình chiếu, điều khiển 3D, tương tác trên trình duyệt | [src/studio](../frontend/src/studio), [Editor.tsx](../frontend/src/studio/Editor.tsx), [workspace.css](../frontend/src/studio/workspace.css) | [web](../tests/web) và [kịch bản demo](DEMO_VI.md) |

## Ranh giới trong backend

HTTP và CLI gọi `StudioService` qua `n1_02b.service`. Lớp này kiểm tra quyền, trạng thái và revision của cảnh, điều phối thao tác ghi qua `StudioStore`. Các phép tính có thể thực hiện trên dữ liệu đã đọc được tách vào [backend/n1_02b/studio](../backend/n1_02b/studio).

| Tệp | Trách nhiệm |
|---|---|
| `boxes.py` | Xử lý loại vật thể, chuyển hộp đã lưu thành đầu vào mô hình hoặc dữ liệu hiển thị theo khung |
| `predictions.py` | Tạo bản xem trước, xác định trạng thái ngoại suy và tính các hộp cần thêm, thay hoặc thu hồi |
| `scene_metrics.py` | Đếm track, trạng thái duyệt và thời gian thao tác từ lịch sử |
| `fallbacks.py` | Ước lượng rủi ro và phân cụm điểm dự phòng |
| `errors.py` | Định nghĩa lỗi nghiệp vụ, mã HTTP và dữ liệu trả về |

Ví dụ khi sửa nội suy, bắt đầu ở `propagate.py` nếu hình học sai. Nếu kết quả xem trước khác kết quả khi lưu, kiểm tra `plan_track_predictions` rồi đối chiếu với `StudioService._sync_track_predictions`. Hàm đầu chỉ lập kế hoạch. Hàm sau ghi thay đổi vào SQLite. Bài hồi quy nằm trong [test_recovery_p0.py](../tests/studio/test_recovery_p0.py).

## Giao diện và đóng gói

- [Trang chủ](../frontend/src/home/HomePage.tsx), [Studio](../frontend/src/studio/StudioApp.tsx) và [dashboard](../frontend/src/dashboard/main.tsx) dựng giao diện bằng React và TSX. Ba tệp HTML ở `frontend/` chỉ khởi động từng trang.
- [Studio](../frontend/src/studio/main.tsx) dùng [SceneQueue](../frontend/src/studio/SceneQueue.tsx) để chọn cảnh. Khi mở một cảnh, [bộ điều khiển](../frontend/src/studio/studio.js) cập nhật các bảng React qua [editorState.ts](../frontend/src/studio/editorState.ts).
- [Vite](../frontend/vite.config.ts) dựng cả ba trang, CSS, Three.js và worker LiDAR vào `frontend/dist/`. Chỉ dữ liệu tĩnh, giấy phép, ảnh, mô hình và phông chữ nằm trong `frontend/public/`. Xem [quy trình kiểm tra và phát hành](../frontend/README.md).
- [Gói Python](../backend/pyproject.toml) chứa mã backend và mô hình ở `backend/n1_02b/data/`. Khi chạy chung, Python phục vụ bản Vite từ `frontend/dist/`. Docker dựng giao diện ở bước riêng, rồi chép kết quả sang ảnh Studio.

## Dữ liệu và nghiên cứu

| Vị trí | Cách sử dụng |
|---|---|
| `backend/n1_02b/data/models/` | Hai mô hình JSON đi kèm gói Python |
| `data/sample-nuscenes/` | Ba cảnh mô phỏng được lưu trong Git |
| `data/studio.sqlite3`, `data/nuscenes-mini/` | Trạng thái làm việc và dữ liệu cảm biến cục bộ. SQLite lưu đường dẫn cảm biến nên cần giữ nguyên vị trí sau khi nhập |
| `scripts/` | Các lệnh chạy từ gốc repo, gồm kiểm tra, dựng demo và benchmark |
| `research/`, `colab/` | Mã thí nghiệm, dữ liệu kiểm toán và môi trường tạo nhãn gợi ý. Một số bản lịch sử dùng đường dẫn tương đối cố định. Xem [hướng dẫn nghiên cứu](../research/README.md) trước khi chạy lại |
| `artifacts/`, `runs/`, `output/playwright/` | Kết quả chạy cục bộ, không đưa vào Git |

## Chạy kiểm thử

Chạy từ gốc repo. Trên hệ thống dùng lệnh `python3`, thay `python` bằng `python3`.

```sh
npm --prefix frontend run build
python -B -m scripts.verify
```

Để chỉ chạy một nhóm, thay `studio` bằng `motion`, `ingest` hoặc `evaluation`. Dữ liệu kiểm thử dùng chung nằm trong [tests/fixtures](../tests/fixtures).

```sh
uv run --project backend python -B -m unittest discover -s tests/studio -t . -v
uv run --project backend python -B -m unittest tests.studio.test_recovery_p0
node --test tests/web.test.mjs
python -B -m scripts.check_snapshot
```

Đặt bài Python mới theo mẫu `tests/<nhóm>/test_*.py` và bài JavaScript theo mẫu `tests/web/test_*.mjs`. Kiểm tra snapshot đối chiếu các bảng đã lưu và mở Studio bằng dữ liệu tạm. Để đo lại chất lượng trên dữ liệu thật, cần chuẩn bị nuScenes theo [README](../README.md).
