# EgoFlow · Gán nhãn cuboid 3D trên LiDAR

Studio hỗ trợ gán nhãn theo Track ID, bù chuyển động xe thu dữ liệu, nội suy giữa hai mốc, ngoại suy có giới hạn, chiếu lên camera và duyệt chất lượng. Mục tiêu của nhóm là giảm thao tác tay khi giữ cùng tiêu chuẩn đầu ra.

**[Những vấn đề chưa giải quyết](docs/LIMITATIONS_VI.md)** · [Kiểm toán 71 đoạn](research/Audit_before_V12/AUDIT_VI.md) · [Mã nghiên cứu](research/README.md) · [Nguồn tài nguyên](docs/attribution.md)

[Kiến trúc đề xuất kết hợp Studio với V8–V11](docs/ARCHITECTURE_V8_V11_VI.md)

## Chạy QC và Legacy bằng một lệnh

Cần Python 3.10+, uv, Node.js 22.13+ và npm. Tải [nuScenes mini](https://www.nuscenes.org/download) theo điều khoản của bộ dữ liệu. Đặt `v1.0-mini/`, `samples/LIDAR_TOP/` và sáu kênh camera trong `data/nuscenes-mini/`. Chạy từ gốc dự án trên Windows, macOS hoặc Linux.

```bash
python scripts/start_demo.py
```

Mở [Studio](http://127.0.0.1:58947/studio.html#/) và chọn **Demo nghiên cứu** hoặc **Đánh giá thuật toán**. Chuyển bộ bằng **QC (8)** và **Legacy (8)**. Mục **Gán nhãn** có hai cảnh trống dùng chung.

- **QC** có một mốc đầu đã duyệt cho từng ca. [Dashboard](http://127.0.0.1:58947/dashboard.html) và [báo cáo V6/V7](docs/STUDIO_QC_VI.md) dùng riêng tám ca này.
- **Legacy** giữ mốc gốc nuScenes. Để thử Multi-Anchor, chọn **Đánh giá thuật toán → Legacy → 03 hoặc 04**. Giữ **Mốc tham chiếu**, chạy một lần với hai mốc, bật **Thêm hai mốc ngoài đoạn** và chạy lại. [Xem mốc của từng ca](docs/DEMO_CASES_VI.md#tám-ca-legacy).

Script cài thư viện, dựng giao diện và tạo `artifacts/demo-combined/` ở lần đầu. Các lần sau dùng lại SQLite để giữ nhãn đã sửa. Hai bộ cũ trong `artifacts/demo/` và `artifacts/demo-dev/` vẫn độc lập. Script đọc cảm biến tại chỗ nên cần giữ nguyên đường dẫn dữ liệu. Dừng bằng Ctrl+C.

| Tùy chọn | Công dụng |
|---|---|
| `--data PATH` | Dùng nuScenes mini ở đường dẫn khác |
| `--demo PATH` | Tạo bộ mới tại đường dẫn chưa tồn tại hoặc mở lại bộ kết hợp đã dựng |
| `--port 58948` | Đổi cổng nếu 58947 đang bận |
| `--prepare-only` | Dựng bộ nghiên cứu và giao diện rồi thoát |
| `--sample` | Chạy ba cảnh mô phỏng đi kèm khi chưa có nuScenes mini |

Để lưu riêng bản sao ảnh và LiDAR, chạy `uv run --project backend --extra lidar python -B -m scripts.prepare_research_demo --data data/nuscenes-mini --demo artifacts/demo-copy` một lần, sau đó mở bằng `python scripts/start_demo.py --demo artifacts/demo-copy`.

## Chạy Studio với ba cảnh mô phỏng

[Kịch bản trình bày, hướng dẫn thao tác và kiểm thử ba cảnh mẫu](docs/DEMO_VI.md)

Dùng Python 3.10 trở lên, uv và Node.js 22.13 trở lên. Từ gốc dự án, cài thư viện và dựng giao diện bằng Vite. Nếu đã có môi trường Python riêng, có thể dùng `python -m pip install -e ./backend` thay `uv sync --project backend` và bỏ tiền tố `uv run --project backend` ở các lệnh bên dưới.

```bash
uv sync --project backend
npm --prefix frontend ci
npm --prefix frontend run build
uv run --project backend python -B -m n1_02b serve --sample
```

Khi chạy lại, chỉ cần lệnh cuối. Sau khi sửa giao diện, dựng lại hoặc dùng Vite dev theo hướng dẫn bên dưới. Có thể dùng `docker compose up --build` để Docker tự dựng và chạy cả hai phần.

Mở [Studio trên máy](http://127.0.0.1:8080/). Chọn cảnh, nhấn **N** để vẽ rồi **K** để lưu mốc đầu. Chuyển khung, kiểm tra cùng vật thể và chỉnh hộp trước khi lưu mốc tiếp theo. Kiểm tra lại đoạn vừa nội suy. SQLite mặc định nằm ở `data/studio.sqlite3`. Đổi cổng bằng `--port` và kho dữ liệu bằng `--db`.

## Benchmark LiDAR

Mở [dashboard](http://127.0.0.1:8080/dashboard.html) từ trang chủ hoặc danh sách cảnh. So sánh V6/V7, chọn một trong [8 ca QC](docs/DEMO_CASES_VI.md) và xem kết quả từng khung. [Số liệu pilot](docs/BENCHMARK_METHODOLOGY.md) và [nghiên cứu V8–V11](research/V8_V11_VI.md) đi kèm bản dựng. Bạn có thể xem khi chạy mẫu. Liên kết mở từng ca trong Studio chỉ xuất hiện nếu bộ demo đang chạy khớp với dữ liệu QC.

## Chạy riêng backend và frontend

Từ gốc dự án, dùng `uv run --project backend python -B -m n1_02b serve --api-only --sample --db artifacts/frontend-test.sqlite3` để mở API ở cổng 8080 với SQLite thử nghiệm. Ở cửa sổ khác, vào `frontend/` và chạy `npm ci` rồi `npm run dev`. Vite chuyển tiếp `/api` đến Python. Xem [cách chạy backend](backend/README.md) và [hướng dẫn giao diện](frontend/README.md).

## Bản đồ dự án

[Cấu trúc mã nguồn và cách bảo trì](docs/STRUCTURE_VI.md) · [Luồng xử lý và API](docs/PIPELINE.md)

| Đường dẫn | Vai trò |
|---|---|
| [backend](backend/README.md) | Python CLI, server, SQLite, xử lý hình học, QC và xuất nhãn |
| [backend/n1_02b/studio](backend/n1_02b/studio) | Chuyển đổi hộp, lập kế hoạch dự đoán, thống kê, lỗi và xử lý dự phòng |
| [frontend](frontend/README.md) | Trang chủ và Studio dùng chung React, TSX và Vite. Mã ở `src/`, tài nguyên tĩnh ở `public/` |
| [tests](tests) | Kiểm thử chia theo Studio, chuyển động, nhập liệu, đánh giá và giao diện |
| [scripts](scripts) | Lệnh kiểm tra dự án, dựng demo và chạy benchmark |
| [data/sample-nuscenes](data/sample-nuscenes) | Ba cảnh mô phỏng đi kèm repo |
| [colab](colab) | Thí nghiệm pre-label ngoại tuyến |
| [research](research) | Các phiên bản thử nghiệm và bảng kết quả tách khỏi runtime |
| [docs](docs) | Kiến trúc, giới hạn, tài liệu kỹ thuật |

## Kiểm tra và phát triển

Từ gốc dự án, dùng Python 3.10+ và Node.js 22.13+ để chạy kiểm thử. Trên Windows có thể chạy trực tiếp bằng PowerShell.

```powershell
npm --prefix frontend run build
python -B -m scripts.verify
```

Lệnh này chạy unittest, kiểm thử JavaScript, kiểm tra sáu JSON của dashboard, hash và số liệu V8–V11, đối chiếu kiểm toán và khởi động Studio trên cổng tạm với SQLite riêng. Hai bài tích hợp cần dữ liệu nuScenes thật, trong đó một bài còn cần đầu ra detector.

Nếu có Make, dùng các lệnh sau.

```bash
make verify
make frontend-check
```

`make verify` gọi cùng bộ kiểm tra trên. `make frontend-check` cài theo lockfile, kiểm kiểu, lint, chạy kiểm thử JavaScript và dựng giao diện bằng Vite.

Xem [hướng dẫn phát triển giao diện](frontend/README.md) để chạy Vite, kiểm tra thay đổi và dựng bản phát hành. Có thể dùng `docker compose up --build` cho demo mẫu. Chỉ dùng trên máy cục bộ hoặc môi trường đã kiểm soát truy cập.

## Phạm vi

Bản chính lấy từ Studio G05 đang chạy trên cổng 58942 tại thời điểm đóng gói. Cổng mặc định của bản clone là 8080. Các bản QC V8–V11 nằm riêng trong nghiên cứu. Không có V12 trong bản này. Chưa có thử nghiệm người dùng đủ điều kiện để kết luận EgoFlow tiết kiệm bao nhiêu thời gian so với CVAT.
