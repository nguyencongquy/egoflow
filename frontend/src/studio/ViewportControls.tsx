export function ViewportControls() {
  return (
    <div className="viewport-bar">
      <div className="viewport-bar-group">
        <label className="draw-class">
          Lớp mới <select id="draw-class" className="select-compact"></select>
        </label>
        <select id="pane-layout" className="select-compact" aria-label="Bố cục quan sát">
          <option value="wide">Chỉnh rộng</option>
          <option value="lidar">LiDAR lớn</option>
          <option value="classic">Tổng quan</option>
        </select>
        <span id="draw-hint" hidden>
          Kéo từ đuôi đến đầu trên LiDAR · Esc hủy
        </span>
        <div className="segmented" role="group" aria-label="Pointer tool">
          <button id="btn-tool-select" type="button" className="seg-btn is-active" data-tool="select">
            Chọn (V)
          </button>
          <button id="btn-tool-draw" type="button" className="seg-btn" data-tool="draw">
            Vẽ hộp (N)
          </button>
          <button id="btn-tool-pin" type="button" className="seg-btn" data-tool="pin">
            Báo lỗi (I)
          </button>
        </div>
      </div>

      <div className="viewport-bar-group">
        <button id="btn-undo" type="button" className="btn btn-xs" disabled title="Undo (Ctrl/Cmd+Z)">
          Hoàn tác
        </button>
        <button type="button" id="section-options" className="btn btn-xs" popoverTarget="section-settings">
          Mặt chiếu ▾
        </button>
        <div id="section-settings" className="section-settings" popover="auto">
          <strong>Chỉnh hộp trên ba mặt chiếu</strong>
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
        <button id="btn-reset-cam" type="button" className="btn btn-xs" title="Reset camera (R)">
          Về toàn cảnh
        </button>
        <button id="btn-focus-box" type="button" className="btn btn-xs" disabled title="Focus selected box">
          Cận cảnh
        </button>
        <button id="btn-open-audit" type="button" className="btn btn-xs">
          Lịch sử
        </button>
        <button id="btn-open-export" type="button" className="btn btn-xs">
          Xuất nhãn
        </button>
      </div>
    </div>
  );
}
