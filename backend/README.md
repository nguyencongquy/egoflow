# Backend EgoFlow

Gói [n1_02b](n1_02b) dùng Python 3.10 trở lên. [cli.py](n1_02b/cli.py) khởi động ứng dụng, [server.py](n1_02b/server.py) xử lý HTTP, [service.py](n1_02b/service.py) điều phối nghiệp vụ và [store.py](n1_02b/store.py) lưu SQLite.

## Chạy riêng API

Từ gốc dự án, dùng uv để tạo môi trường `backend/.venv` và giữ đường dẫn dữ liệu tính từ thư mục gốc.

```powershell
uv sync --project backend
uv run --project backend python -B -m n1_02b serve --api-only --sample --db artifacts/frontend-test.sqlite3
```

Nếu dùng môi trường Python riêng, cài `python -m pip install -e ./backend` rồi dùng `python -B -m n1_02b` với cùng tham số. Kiểm tra [trạng thái API](http://127.0.0.1:8080/api/health). Chế độ `--api-only` trả về 404 tại `/` và `/studio.html`. Chạy [Vite](../frontend/README.md) để mở giao diện.

## Chạy chung

```powershell
npm --prefix frontend ci
npm --prefix frontend run build
uv run --project backend python -B -m n1_02b serve --sample
```

Python dùng `frontend/dist/` khi chạy từ mã nguồn. SQLite mặc định ở `data/studio.sqlite3`. Có thể bỏ `--sample` khi dữ liệu đã tồn tại.

## Đóng gói

- `docker build --target backend -t egoflow-api .` tạo ảnh API. Khi chạy, gắn thư mục dữ liệu vào `/data`.
- `docker compose up --build` dựng cả giao diện và backend, phục vụ chung ở cổng 8080.
- `python -m pip wheel ./backend --no-deps` tạo gói Python độc lập chứa backend và hai mô hình. Khi cài từ wheel, dùng `--api-only` hoặc chỉ định `--web-dir frontend/dist` để chạy kèm giao diện đã dựng.

Xem [bản đồ mã nguồn và kiểm thử](../docs/STRUCTURE_VI.md).
