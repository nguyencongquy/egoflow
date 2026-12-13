import { BarChartOutlined, BookOutlined, PlusOutlined, SearchOutlined, DownOutlined } from "@ant-design/icons";
import { useEffect, useReducer, useState } from "react";
import { api, type Scene, type Batch } from "./api";
import { showToast } from "./state.js";
import { SceneTable } from "./SceneTable";
import { ImportDialogs } from "./ImportDialogs";
import { ResearchCases } from "./ResearchCases";

const statuses = [
  ["all", "Tất cả trạng thái"],
  ["todo", "Chưa làm"],
  ["pre_labeled", "Có nhãn gợi ý"],
  ["in_labeling", "Đang gán nhãn"],
  ["in_qa", "Chờ kiểm tra"],
  ["rework", "Cần sửa"],
  ["approved", "Đã duyệt"],
  ["exported", "Đã xuất"],
];

export function SceneQueue({ active, role }: { active: boolean; role: string }) {
  const [status, setStatus] = useState("all");
  const [batch, setBatch] = useState("all");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [scenes, setScenes] = useState<Scene[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [version, refresh] = useReducer((n) => n + 1, 0);
  const [panel, setPanel] = useState<"guide" | "import" | null>(null);
  const [error, setError] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const empty = loaded && !scenes.length && status === "all" && batch === "all" && !query;
  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(search), 180);
    return () => window.clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    if (!active) return;
    let current = true;
    setError(false);
    api
      .listScenes({ status, batch_id: batch, q: query })
      .then((data) => {
        if (!current) return;
        setScenes(data.scenes || []);
        setBatches(data.batches || []);
        setLoaded(true);
      })
      .catch((error) => {
        if (current) {
          setError(true);
          showToast(error.message, "error");
        }
      });
    return () => {
      current = false;
    };
  }, [active, status, batch, query, role, version]);

  async function loadSample() {
    try {
      const res = await api.ingestSample(false);
      const count = res.ingest?.ingested?.length || 0;
      showToast(
        count
          ? `Đã tải ${count} cảnh mẫu và ${res.prelabels?.imported || 0} nhãn gợi ý.`
          : "Các cảnh mẫu đã có trong danh sách.",
        "ok",
      );
      refresh();
    } catch (error) {
      showToast(error instanceof Error ? error.message : String(error), "error");
    }
  }
  const open = (id: string) => document.querySelector<HTMLDialogElement>(id)?.showModal();
  const filtered = !!search || status !== "all" || batch !== "all";
  function reset() {
    setStatus("all");
    setBatch("all");
    setSearch("");
    setQuery("");
  }

  return (
    <>
      <main hidden={!active} id="view-queue" className="view-queue">
        <header className="queue-intro" id="tasks">
          <div>
            <h1>Chọn cảnh thực hành</h1>
            <p>
              Mở cảnh để xem dữ liệu hoặc chọn <strong>Bắt đầu</strong> để nhận cảnh và gán nhãn.
            </p>
          </div>
          <div className="queue-actions">
            <a className="btn" href="/dashboard.html"><BarChartOutlined /> Benchmark</a>
            <button
              className="btn"
              type="button"
              aria-expanded={panel === "guide"}
              aria-controls="queue-guide"
              onClick={() => setPanel(panel === "guide" ? null : "guide")}
            >
              <BookOutlined /> Hướng dẫn
            </button>
            <button
              type="button"
              className="btn btn-primary"
              aria-expanded={panel === "import"}
              aria-controls="queue-add"
              onClick={() => setPanel(panel === "import" ? null : "import")}
            >
              <PlusOutlined /> Thêm dữ liệu
            </button>
          </div>
        </header>
        <section className="queue-help demo-guide" id="queue-guide" hidden={panel !== "guide"}>
          <h2>Thử nội suy từ mốc đầu hoặc mốc cuối</h2>
          <ol>
            <li>
              Chọn mốc đã lưu <b>●</b> hoặc mốc tham chiếu <b>◆</b>. Với nhãn gợi ý <b>▸</b>, kiểm tra rồi nhấn{" "}
              <kbd>K</kbd> để đặt mốc. Với cảnh trống, nhấn <kbd>N</kbd>, kéo từ đuôi đến đầu xe và nhấn{" "}
              <kbd>K</kbd>.
            </li>
            <li>
              Giữ nguyên ID. Chọn một khung trước hoặc sau mốc, cách ít nhất hai bước. Nếu chưa thấy hộp, nhấn{" "}
              <kbd>K</kbd> để mở nháp. Căn lại theo điểm LiDAR rồi nhấn <kbd>K</kbd> để lưu.
            </li>
            <li>
              Khi bật tự nội suy, kiểm tra từng hộp <b>▪</b> giữa hai mốc. Dùng <kbd>Delete</kbd> để xóa hộp
              đang chọn và <kbd>Ctrl</kbd> + <kbd>Z</kbd> để hoàn tác.
            </li>
          </ol>
        </section>
        <section className="queue-help" id="queue-add" hidden={panel !== "import"}>
          <h2>Thêm dữ liệu</h2>
          <div className="queue-import">
            <p>
              <strong>nuScenes</strong> · Thư mục trên máy chạy Studio có <code>samples/</code> và{" "}
              <code>v1.0-mini/scene.json</code>.
            </p>
            <p>
              <strong>JSON</strong> · Nhãn gợi ý chuẩn Studio hoặc nuScenes results, gồm frame, ID và hình học
              hộp.
            </p>
          </div>
          <div className="queue-header-actions">
            <button onClick={() => open("#dialog-ingest")} id="btn-open-ingest" className="btn btn-sm">
              Mở thư mục nuScenes
            </button>
            <button
              onClick={() => open("#dialog-prelabels")}
              id="btn-open-prelabels-batch"
              className="btn btn-sm"
            >
              Nhập nhãn gợi ý JSON
            </button>
            <button onClick={loadSample} id="btn-load-sample" className="btn btn-sm">
              Tạo cảnh mô phỏng
            </button>
          </div>
        </section>
        <ResearchCases />
        <section className="scene-browser" aria-label="Danh sách cảnh">
          <div className="queue-toolbar">
            <label className="queue-search">
              <SearchOutlined />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                id="filter-search"
                type="search"
                aria-label="Tìm cảnh"
                placeholder="Tìm cảnh hoặc mô tả"
              />
            </label>
            <select
              aria-label="Lọc theo trạng thái"
              id="filter-status"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
            >
              {statuses.map(([key, label]) => (
                <option value={key} key={key}>
                  {label}
                </option>
              ))}
            </select>
            <select
              aria-label="Lọc theo lô"
              id="filter-batch"
              value={batch}
              onChange={(e) => setBatch(e.target.value)}
            >
              <option value="all">Tất cả các lô</option>
              {batches.map((b) => (
                <option key={b.batch_id} value={b.batch_id}>
                  {b.name} ({b.done_count}/{b.scene_count})
                </option>
              ))}
            </select>
          </div>
          {error ? (
            <div className="empty-state" role="alert">
              <p>Không tải được danh sách cảnh.</p>
              <button className="btn" onClick={refresh}>
                Thử lại
              </button>
            </div>
          ) : !loaded ? (
            <p className="empty-state" role="status">
              Đang tải danh sách cảnh…
            </p>
          ) : empty ? (
            <div id="queue-empty" className="empty-state">
              <h2>Chưa có cảnh</h2>
              <p>Tạo ba cảnh mô phỏng hoặc mở thư mục nuScenes trong mục Thêm dữ liệu.</p>
              <button onClick={loadSample} id="btn-empty-sample" type="button" className="btn btn-primary">
                Tạo cảnh mô phỏng
              </button>
            </div>
          ) : (
            <SceneTable scenes={scenes} role={role} />
          )}
          {loaded && !error && (
            <footer className="queue-count">
              <span role="status">
                {scenes.length} cảnh{filtered ? " phù hợp" : ""}
              </span>
              {filtered && (
                <button className="reset-filters" type="button" onClick={reset}>
                  Xóa bộ lọc
                </button>
              )}
            </footer>
          )}
        </section>
        <details className="results">
          <summary>
            <BarChartOutlined /> Kết quả thử nghiệm trên nuScenes · 5 cảnh <DownOutlined />
          </summary>
          <h3>Thêm một mốc sớm giúp đặt hộp gần xe hơn</h3>
          <p>
            G05 so vị trí tâm hộp dự đoán ở khung 4 với nhãn chuẩn trên 82 đoạn khó. Thanh ngắn hơn có nghĩa là
            lệch ít hơn.
          </p>
          <div>
            Chỉ đánh khung 0 <meter min={0} max={21} value={20.56}></meter> 20,56 m
          </div>
          <div>
            Đánh khung 0 và 2 <meter min={0} max={21} value={1.76}></meter> 1,76 m
          </div>
          <p>
            Sai số trung vị giảm. 79 đoạn tốt hơn, 2 kém hơn và 1 bằng nhau. Vẫn còn 35 đoạn lệch từ 2 m. Khi xe
            rẽ hoặc phanh, hãy kiểm tra lại ảnh trước khi xác nhận.
          </p>
          <small>Thử nghiệm dùng mốc chuẩn của nuScenes mini. Thời gian gán nhãn thực tế chưa được đo.</small>
        </details>
      </main>
      <ImportDialogs
        scenes={scenes}
        onImported={() => {
          setPanel(null);
          reset();
          refresh();
        }}
      />
    </>
  );
}
