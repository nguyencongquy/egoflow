import { SettingsHeading } from "./Settings";
import { HistoryOutlined, LayoutOutlined, ScanOutlined, SlidersOutlined } from "@ant-design/icons";

export function ViewportControls() {
  return (
    <div className="viewport-bar">
      <div className="viewport-bar-group">
        <label className="draw-class">
          Lớp mới <select id="draw-class" className="select-compact"></select>
        </label>
        <label className="view-layout">
          <LayoutOutlined />
          <select id="pane-layout" className="select-compact" aria-label="Bố cục quan sát">
            <option value="wide">Mở rộng</option>
            <option value="lidar">LiDAR lớn</option>
            <option value="classic">Tổng quan</option>
          </select>
        </label>
      </div>

      <div className="viewport-bar-group">
        <button type="button" id="section-options" className="btn btn-xs" popoverTarget="section-settings">
          <SlidersOutlined /> Mặt chiếu
        </button>
        <div id="section-settings" className="section-settings studio-settings" popover="auto" aria-label="Mặt chiếu">
          <SettingsHeading title="Cài đặt mặt chiếu" />
          <div className="section-options">
            <label>
              Lát cắt{" "}
              <select id="section-depth" defaultValue="3">
                  <option value="1">+1 m</option>
                  <option value="3">+3 m</option>
                  <option value="6">+6 m</option>
              </select>
            </label>
            <label>
              <input type="checkbox" id="section-axes" defaultChecked /> Trục XYZ
            </label>
          </div>
          <dl>
            <dt>Trong hộp</dt>
            <dd>Di chuyển hộp</dd>
            <dt>Cạnh / góc</dt>
            <dd>Đổi một / hai kích thước</dd>
            <dt>Alt + kéo</dt>
            <dd>Chỉnh chậm 5 lần</dd>
            <dt>Shift + kéo ngang</dt>
            <dd>Xoay hộp</dd>
            <dt>Esc khi kéo</dt>
            <dd>Hủy lần kéo này</dd>
            <dt>Nhấp đúp</dt>
            <dd>Đặt lại góc nhìn</dd>
          </dl>
          <p>Kéo vùng trống hoặc dùng chuột phải để dịch góc nhìn. Cuộn tại điểm cần phóng to.</p>
          <p>Bật 360° để xoay góc nhìn. Tắt 360° để tiếp tục chỉnh hộp.</p>
          <strong>Perspective · LiDAR</strong>
          <p>Kéo chuột trái để xoay, chuột phải để dịch. Alt + nhấp đúp điểm LiDAR để chọn vùng.</p>
        </div>
        <button id="btn-reset-cam" type="button" className="btn btn-xs" title="Về toàn cảnh (R)">
          <ScanOutlined /> Toàn cảnh
        </button>
        <button id="btn-open-audit" type="button" className="btn btn-xs">
          <HistoryOutlined /> Lịch sử
        </button>
      </div>
    </div>
  );
}
