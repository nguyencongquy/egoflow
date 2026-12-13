# Frontend EgoFlow

Trang chủ, Studio và dashboard dùng React, TypeScript và [Vite](vite.config.ts). Ba tệp `index.html`, `studio.html` và `dashboard.html` chỉ khai báo thông tin trang, điểm gắn React và mô-đun khởi động. Các đường dẫn cũ như `/studio.html#/scenes/...` vẫn mở thẳng vào cảnh.

| Phần cần sửa | Mã nguồn |
|---|---|
| Trang chủ và nội dung nghiên cứu | [HomePage.tsx](src/home/HomePage.tsx), [ResearchStory.tsx](src/home/ResearchStory.tsx), [BenchmarkResults.tsx](src/home/BenchmarkResults.tsx) |
| Benchmark LiDAR và kết quả từng khung | [Dashboard](src/dashboard/main.tsx), [CSS](src/dashboard/dashboard.css), [dữ liệu](../dashboard-data) |
| Logo dùng chung | [Logo.tsx](src/Logo.tsx) |
| Điều hướng và thanh trên của Studio | [StudioApp.tsx](src/studio/StudioApp.tsx), [StudioHeader.tsx](src/studio/StudioHeader.tsx) |
| Chọn cảnh, tìm kiếm và lọc | [SceneQueue.tsx](src/studio/SceneQueue.tsx), [SceneTable.tsx](src/studio/SceneTable.tsx), [queue.css](src/studio/queue.css) |
| Nhập dữ liệu | [ImportDialogs.tsx](src/studio/ImportDialogs.tsx) |
| Không gian gán nhãn | [Editor.tsx](src/studio/Editor.tsx), [workspace.tsx](src/studio/workspace.tsx), [workspace.css](src/studio/workspace.css) |
| Danh sách vật thể, thuộc tính và dòng thời gian | [TrackPanels.tsx](src/studio/TrackPanels.tsx), [Inspector.tsx](src/studio/Inspector.tsx), [sidebar.css](src/studio/sidebar.css), [Timeline.tsx](src/studio/Timeline.tsx), [timeline.css](src/studio/timeline.css) |
| Điều khiển 3D và kéo hộp | [studio.js](src/studio/studio.js), [lidar-navigation.js](src/studio/lidar-navigation.js) |
| Chỉnh hộp trên mặt chiếu | [section-input.js](src/studio/section-input.js), [section-drag.js](src/studio/section-drag.js), [section-overlay.js](src/studio/section-overlay.js) |
| Xử lý màu LiDAR | [worker](src/studio/lidar-color-worker.js) |
| Kết nối backend | [api.ts](src/studio/api.ts) |
| Three.js và tài nguyên tĩnh | [src/vendor](src/vendor), [public](public) |

Studio khởi tạo một cây React. Bộ điều khiển cảnh gửi trạng thái đến từng thành phần qua [editorState.ts](src/studio/editorState.ts). Khi thay đổi bố cục, giữ các `id` mà bộ điều khiển dùng để tìm canvas, trường nhập liệu và nút thao tác. Kiểm tra cả đường dẫn trực tiếp tới cảnh và thao tác quay lại danh sách.

## Phát triển

Từ gốc dự án, chạy [API](../backend/README.md) ở cổng 8080. Ở cửa sổ khác, dùng Node.js 22.13 trở lên.

```powershell
cd frontend
npm ci
npm run dev -- --port 5187 --strictPort
```

Mở [trang chủ](http://127.0.0.1:5187/) hoặc [Studio](http://127.0.0.1:5187/studio.html). Vite chuyển `/api` tới Python. Có thể đặt `$env:EGOFLOW_API_URL = "http://127.0.0.1:8081"` trước khi khởi chạy Vite. Lưu hoặc xóa nhãn sẽ thay đổi SQLite của backend được chọn.

## Kiểm tra và dựng bản phát hành

Trong `frontend/`, chạy các lệnh sau.

```powershell
npm run typecheck
npm run lint
npm test
npm run build
npm run preview
```

Kiểm tra [kịch bản demo](../docs/DEMO_VI.md) trên địa chỉ preview. Vite tạo các tệp có tên chứa mã băm cho cả ba trang, React, CSS, Three.js và worker. Không chỉnh sửa hoặc commit `dist/`.

Để kiểm tra [bố cục trang chọn cảnh](../tests/browser/scene-queue.js) ở tám độ rộng và thao tác xóa bộ lọc, chạy Vite ở cổng 5187 với dữ liệu mẫu. Từ `frontend/`, dùng Playwright CLI trong một phiên riêng.

```powershell
npx @playwright/cli -s=queue-test open "http://127.0.0.1:5187/studio.html#/"
npx @playwright/cli -s=queue-test run-code --filename ../tests/browser/scene-queue.js
npx @playwright/cli -s=queue-test close
```

Để kiểm tra [36 thao tác kéo hộp](../tests/browser/section-drag.js), dùng một phiên trình duyệt riêng và SQLite thử nghiệm. Mở `sample-parking-lot`, nhận cảnh và giữ bố cục mặc định ở F0. Chạy `npx @playwright/cli -s=queue-test run-code --filename ../tests/browser/section-drag.js` trước khi đóng phiên `queue-test`. Bài kiểm tra dùng xe thứ hai trong danh sách gốc, đối chiếu tọa độ và kích thước sau mỗi lượt kéo rồi hủy bản nháp bằng Esc.

Trong cùng phiên thử nghiệm, chạy `npx @playwright/cli -s=queue-test run-code --filename ../tests/browser/sidebar.js` để kiểm tra chọn vật thể, lọc, đổi tab, hoàn nguyên nháp và bố cục thanh bên. [Bài kiểm tra dòng thời gian](../tests/browser/timeline.js) dùng cùng cú pháp với một cảnh mẫu đang mở.

Để kiểm tra [dashboard](../tests/browser/dashboard.js), mở `/dashboard.html` với bộ demo QC mới, rồi chạy `npx @playwright/cli -s=queue-test run-code --filename ../tests/browser/dashboard.js` trong phiên tương ứng. Bài kiểm tra duyệt các phép thử, kết quả theo khung và liên kết tới 8 ca. Vite đọc trực tiếp JSON tại `dashboard-data/` và `research/v8_v11_metrics.json` từ gốc repo khi dựng giao diện.

Để triển khai riêng, phục vụ nội dung `dist/` ở gốc website và chuyển tiếp `/api` tới Python. `EGOFLOW_API_URL` chỉ cấu hình Vite khi phát triển và xem thử. Để chạy chung, xem [hướng dẫn tại gốc dự án](../README.md#chạy-studio).
