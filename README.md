# EgoFlow · Gán nhãn cuboid 3D trên LiDAR

Studio hỗ trợ gán nhãn theo Track ID, bù chuyển động xe thu dữ liệu, nội suy giữa hai mốc, ngoại suy có giới hạn, chiếu lên camera và duyệt chất lượng. Mục tiêu của nhóm là giảm thao tác tay khi giữ cùng tiêu chuẩn đầu ra.

**[Những vấn đề chưa giải quyết](docs/LIMITATIONS_VI.md)** · [Kiểm toán 71 đoạn](research/Audit_before_V12/AUDIT_VI.md) · [Mã nghiên cứu](research/README.md) · [Nguồn tài nguyên](docs/attribution.md)

[Kiến trúc đề xuất kết hợp Studio với V8–V11](docs/ARCHITECTURE_V8_V11_VI.md)

## Chạy Studio

Cần Python 3.10 trở lên. Bản dựng giao diện đã có sẵn. Không cần Node để chạy demo mẫu.

```bash
git clone https://github.com/trahoangdev/n1-02b-egoflow.git
cd n1-02b-egoflow
python3 -B -m n1_02b serve --sample
```

Mở [Studio trên máy](http://127.0.0.1:8080/). Chọn cảnh, nhấn **N** để vẽ rồi **K** để lưu mốc đầu. Chuyển khung, kiểm tra cùng vật thể và chỉnh hộp trước khi lưu mốc tiếp theo. Kiểm tra lại đoạn vừa nội suy. SQLite mặc định nằm ở `data/studio.sqlite3`. Đổi cổng bằng `--port` và kho dữ liệu bằng `--db`.

## Dựng 8 cảnh nghiên cứu và 2 cảnh trống

Tải [nuScenes mini](https://www.nuscenes.org/download) theo điều khoản của bộ dữ liệu. Đặt thư mục có `v1.0-mini/`, `samples/LIDAR_TOP/` cùng sáu kênh camera tại `data/nuscenes-mini/`. Chạy từ gốc dự án. Dùng thư mục đầu ra mới để tránh ghi đè.

```bash
mkdir -p artifacts/demo/demo_database
python3 -B -m scripts.prepare_research_demo --data data/nuscenes-mini --demo artifacts/demo
N1_RESEARCH_DATA="$PWD/artifacts/demo/scenarios" python3 -B -m n1_02b serve --db artifacts/demo/demo_database/verified.sqlite3 --port 8080
```

Các cảnh nghiên cứu có mốc tham chiếu cài sẵn để đối chiếu. Dùng cảnh trống khi cần đo thao tác người thật. Không di chuyển thư mục cảm biến sau khi dựng vì đường dẫn được lưu trong SQLite. Git không mang theo trạng thái chỉnh sửa của một máy.

## Bản đồ dự án

| Đường dẫn | Vai trò |
|---|---|
| [n1_02b](n1_02b) | Python CLI, server, SQLite, xử lý hình học, QC và xuất nhãn |
| [n1_02b/web](n1_02b/web) | Giao diện Studio đang phục vụ, thư viện và tài nguyên |
| [frontend/src](frontend/src) | Mã nguồn React và TypeScript của workspace |
| [tests](tests) · [scripts](scripts) | Kiểm thử, tạo demo và benchmark |
| [colab](colab) | Thí nghiệm pre-label ngoại tuyến |
| [research](research) | Các phiên bản thử nghiệm và bảng kết quả tách khỏi runtime |
| [docs](docs) | Kiến trúc, giới hạn, tài liệu kỹ thuật |

## Kiểm tra và phát triển

```bash
make verify
make frontend-check
```

Lệnh đầu chạy unittest, Node test, kiểm dữ liệu kiểm toán và mở Studio trên cổng tạm. Một số test cần nuScenes và kết quả detector cục bộ. Lệnh thứ hai cần npm, cài theo lockfile, kiểm kiểu, lint và dựng lại `n1_02b/web/workspace/`. Có thể dùng `docker compose up --build` cho demo mẫu. Chỉ dùng trên máy cục bộ hoặc môi trường đã kiểm soát truy cập.

## Phạm vi

Bản chính lấy từ Studio G05 đang chạy trên cổng 58942 tại thời điểm đóng gói. Cổng mặc định của bản clone là 8080. Các bản QC V8–V11 nằm riêng trong nghiên cứu. Không có V12 trong bản này. Chưa có thử nghiệm người dùng đủ điều kiện để kết luận EgoFlow tiết kiệm bao nhiêu thời gian so với CVAT.
