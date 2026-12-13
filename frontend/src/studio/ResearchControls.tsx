export function ResearchControls() {
  return (
    <details id="research-panel" className="research-panel" hidden>
      <summary>Thông tin nghiên cứu</summary>
      <div id="research-summary"></div>
      <div id="research-anchors" className="research-anchor-buttons"></div>
      <a id="research-mode-link"></a>
      <div id="research-controls" hidden>
        <p className="research-note">
          Đối chiếu nhãn tham chiếu. Kết quả tính lại tại thời điểm chạy, chỉ để đánh giá.
        </p>
        <label>
          Thuật toán <select id="research-method"></select>
        </label>
        <label>
          Nguồn mốc{" "}
          <select id="research-input">
            <option value="seeded">Mốc tham chiếu</option>
            <option value="workspace">Mốc đang lưu</option>
          </select>
        </label>
        <label hidden>
          <input id="research-outer" type="checkbox" /> <span id="research-outer-label"></span>
        </label>
        <button id="research-run" type="button" className="btn btn-sm btn-primary">
          Chạy so sánh
        </button>
        <fieldset className="research-layers">
          <legend>Lớp hiển thị</legend>
          <label>
            <input type="checkbox" defaultValue="gt" /> <span data-layer="gt">Tham chiếu</span>
          </label>
          <label>
            <input type="checkbox" defaultValue="baseline" /> <span data-layer="baseline">Baseline</span>
          </label>
          <label>
            <input type="checkbox" defaultValue="prediction" defaultChecked />{" "}
            <span data-layer="prediction">Dự đoán</span>
          </label>
          <label>
            <input type="checkbox" defaultValue="anchor" defaultChecked /> <span data-layer="anchor">Mốc</span>
          </label>
          <label>
            <input type="checkbox" defaultValue="trajectory" /> Quỹ đạo
          </label>
          <label>
            <input type="checkbox" defaultValue="error" /> Sai số vị trí
          </label>
        </fieldset>
        <p id="research-result" role="status"></p>
        <button id="research-worst" type="button" className="btn btn-sm" hidden>
          Đến khung sai số lớn nhất
        </button>
        <p id="research-frame-report"></p>
        <button id="research-oracle" type="button" className="btn btn-xs">
          Tìm cặp xa nhất · hậu kiểm
        </button>
        <p id="research-oracle-result" className="research-note" role="status"></p>
      </div>
    </details>
  );
}
