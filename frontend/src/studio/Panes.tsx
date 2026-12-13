import {
  AimOutlined, AppstoreOutlined, BorderOutlined, CloudOutlined, FullscreenOutlined,
  ReloadOutlined, RotateLeftOutlined, RotateRightOutlined, SlidersOutlined,
  VideoCameraOutlined, EyeOutlined,
} from "@ant-design/icons";
import { lidarOnlyFrame } from "./editorState";

export function LidarPane() {
  return (
    <div id="viewport-grid" className="viewport-grid" data-mode="3d">
      <div id="three-wrap" className="canvas-pane">
        <div
          id="three-mount"
          className="three-mount"
          tabIndex={0}
          aria-label="Đám mây điểm LiDAR 3D"
        ></div>
        <div className="lidar-controls">
          <div className="lidar-tools" role="group" aria-label="Chế độ hiển thị LiDAR">
            <button type="button" data-lidar-mode="overview" aria-pressed="true">
              Toàn cảnh
            </button>
            <button type="button" data-lidar-mode="annotation" aria-pressed="false">
              Gán nhãn
            </button>
            <label id="lidar-box-toggle" title="Hiện hộp trong toàn cảnh">
              <input id="lidar-overview-boxes" defaultChecked type="checkbox" /> Hộp
            </label>
          </div>
          <div className="lidar-actions" role="group" aria-label="Điều hướng camera LiDAR">
            <button type="button" id="lidar-focus" title="Cận cảnh vật thể" aria-label="Cận cảnh LiDAR" disabled>
              <AimOutlined />
            </button>
            <button type="button" id="lidar-views-button" popoverTarget="lidar-views"
              aria-label="Góc nhìn LiDAR" title="Chọn góc nhìn và xoay">
              <EyeOutlined />
            </button>
            <button type="button" id="lidar-reset" title="Đặt lại góc nhìn (R)" aria-label="Đặt lại góc nhìn LiDAR">
              <ReloadOutlined />
            </button>
            <button type="button" id="lidar-settings-button" popoverTarget="lidar-settings"
              aria-label="Cài đặt hiển thị LiDAR" title="Cài đặt hiển thị LiDAR">
              <SlidersOutlined />
            </button>
            <button type="button" id="lidar-fullscreen" aria-label="Toàn màn hình LiDAR"
              aria-pressed="false" title="Toàn màn hình LiDAR">
              <FullscreenOutlined />
            </button>
          </div>
        </div>
        <div id="lidar-views" popover="auto">
          <label htmlFor="lidar-preset">Góc nhìn</label>
          <select id="lidar-preset" aria-label="Góc nhìn LiDAR 3D">
            <option value="perspective">Phối cảnh</option>
            <option value="top">Từ trên</option>
            <option value="front">Từ trước</option>
            <option value="rear">Từ sau</option>
            <option value="side">Từ bên</option>
          </select>
          <button type="button" data-lidar-rotate="-15" aria-label="Xoay trái 15 độ">
            <RotateLeftOutlined /> Trái 15°
          </button>
          <button type="button" data-lidar-rotate="15" aria-label="Xoay phải 15 độ">
            <RotateRightOutlined /> Phải 15°
          </button>
        </div>
        <div id="lidar-settings" popover="auto">
          <strong>Hiển thị LiDAR 3D</strong>
          <label>
            Màu điểm{" "}
            <select id="lidar-color">
              <option value="rgb">RGB camera</option>
              <option value="height">Theo độ cao</option>
              <option value="mono">Đơn sắc</option>
            </select>
          </label>
          <label>
            Kích thước điểm{" "}
            <input id="lidar-size" type="range" defaultValue="1.5" min="1" max="4" step="0.25" />
          </label>
          <label>
            Độ sáng{" "}
            <input id="lidar-brightness" type="range" defaultValue="1" min="0.6" max="1.6" step="0.05" />
          </label>
          <label>
            <input id="lidar-dim" type="checkbox" /> Làm tối điểm ngoài hộp khi gán nhãn
          </label>
          <label>
            <input id="lidar-free-orbit" type="checkbox" defaultChecked /> Xoay tự do theo chiều dọc
          </label>
        </div>
        <div className="lidar-footer">
          <output id="lidar-rgb-status" className="lidar-status" aria-live="off"></output>
          <label className="ego-toggle" title="Mô hình minh họa · Mũi tên chỉ hướng đầu xe">
            <input type="checkbox" id="lidar-ego" defaultChecked /> Xe<span> thu dữ liệu</span>
          </label>
        </div>
        <div id="three-fallback" className="three-fallback" hidden>
          <p>Trình duyệt không mở được WebGL.</p>
        </div>
      </div>
    </div>
  );
}

function LidarReadout() {
  const frame = lidarOnlyFrame.useSnapshot();
  if (!frame) return null;
  const box = frame.selected;
  const values = box ? [box.size[1], box.size[0], box.size[2], ...box.center] : [];
  return (
    <div className="lidar-readout">
      <p className="camera-note">
        <VideoCameraOutlined /> Khung này không có ảnh RGB
      </p>
      {box ? (
        <>
          <div className="readout-heading">
            <strong>
              <AimOutlined /> {box.name}
            </strong>
            <span>Góc xoay {box.yaw.toFixed(1)}°</span>
          </div>
          <dl>
            {["Dài", "Rộng", "Cao", "Tâm X", "Tâm Y", "Tâm Z"].map((label, i) => {
              const value = values[i];
              return (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>
                    {value.toFixed(2)} <small>m</small>
                  </dd>
                </div>
              );
            })}
          </dl>
          {box.editable && (
            <p className="readout-tips">
              <kbd>Alt</kbd> Chỉnh chậm <kbd>Shift</kbd> Xoay <kbd>K</kbd> Đặt mốc
            </p>
          )}
        </>
      ) : (
        <div className="readout-empty">
          <AimOutlined />
          <strong>Chọn một vật thể</strong>
          <span>Xem kích thước và vị trí hộp trên LiDAR.</span>
        </div>
      )}
    </div>
  );
}

export function CameraPane() {
  return (
    <section id="camera-strip" className="pane-source">
      <LidarReadout />
      <div className="rgb-tools">
        <select id="camera-choice" className="select-compact" aria-label="Camera hiển thị"></select>
        <button type="button" id="zoom-out" hidden title="Trở lại lưới camera">
          <AppstoreOutlined /> 6 camera
        </button>
        <label title="Hiện hộp 3D">
          <input id="rgb-boxes" aria-label="Hộp 3D" type="checkbox" defaultChecked />
          <BorderOutlined /> <span>Hộp 3D</span>
        </label>
        <label title="Hiện điểm LiDAR">
          <input id="rgb-points" aria-label="Điểm LiDAR" type="checkbox" />
          <CloudOutlined /> <span>LiDAR</span>
        </label>
      </div>
      <div id="rgb-grid"></div>
      <small id="rgb-status">Bấm ảnh để phóng to</small>
    </section>
  );
}

const sections = {
  top: ["Trên", "trên"],
  front: ["Sau", "sau"],
  side: ["Bên", "bên"],
};

export function SectionPane({ view }: { view: keyof typeof sections }) {
  const [label, face] = sections[view];
  return (
    <div className="pane-source" id={`pane-${view}`}>
      <canvas width={560} height={280} tabIndex={-1} aria-label={label} hidden />
      <p>Chọn hộp để xem mặt {face}.</p>
    </div>
  );
}
