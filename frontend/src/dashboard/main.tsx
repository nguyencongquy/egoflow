import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Logo } from "../Logo";
import overview from "../../../dashboard-data/overview.json";
import results from "../../../dashboard-data/algorithm-comparison.json";
import ground from "../../../dashboard-data/ground-segmentation.json";
import limits from "../../../dashboard-data/research-limitations.json";
import cases from "../../../dashboard-data/demo-cases.json";
import frames from "../../../dashboard-data/per-frame-results.json";
import research from "../../../research/v8_v11_metrics.json";
import "./dashboard.css";

const tasks = {
  I: "Nội suy chính", L: "Nội suy 16 bước", P: "Dự báo +1 đến +4", T: "Bám scan +1",
  clean: "Mốc sạch", noise: "Mốc nhiễu", gross: "Lệch ngang 2 m", Inoise: "Nội suy từ mốc nhiễu",
};
const count = (n: number) => n.toLocaleString("vi-VN");
const rate = (n: number) => n.toLocaleString("vi-VN", { style: "percent", maximumFractionDigits: 1 });
const measure = (n: number | null) => n?.toLocaleString("vi-VN", { maximumFractionDigits: 3 }) ?? "—";

function Comparison() {
  const [task, setTask] = useState<keyof typeof tasks>("I");
  const score = results[task];
  const net = score.rescued - score.broken;
  const whole = task === "I" || task === "L" || task === "P" ? limits.whole_windows[task] : null;
  const flags = task === "I" || task === "L" || task === "noise" ? ground[task] : null;
  return (
    <section aria-labelledby="comparison">
      <div className="heading">
        <h2 id="comparison">So sánh theo khung</h2>
        <select aria-label="Phép thử" value={task} onChange={e => setTask(e.target.value as keyof typeof tasks)}>
          {Object.entries(tasks).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </div>
      <div className="comparison" aria-live="polite">
        <div>
          <p>{count(score.valid)} / {count(score.total)} vị trí có tham chiếu hợp lệ</p>
          {[score.v6, score.v7_trial].map((value, i) => (
            <div className="bar" key={i}>
              <b>{i ? "V7 thử nghiệm" : "V6"}</b>
              <span>{count(value)} hộp đạt</span>
              <strong>{rate(value / score.valid)}</strong>
              <div className="track"><div style={{width: rateWidth(value, score.valid)}} /></div>
            </div>
          ))}
        </div>
        <div className="change">
          <p>Chênh lệch số hộp đạt</p>
          <strong className={net < 0 ? "loss" : ""}>{net > 0 ? "+" : ""}{net}</strong>
          <div><b>{score.rescued}</b> từ trượt sang đạt</div>
          <div><b className="loss">{score.broken}</b> từ đạt sang trượt</div>
        </div>
      </div>
      {whole && <p className="note">
        <b>Đạt toàn đoạn</b> · V6 đạt {whole.v6}/{whole.n}, V7 đạt {whole.v7_trial}/{whole.n}.
        Có {whole.fully_scored} đoạn đủ tham chiếu ở mọi khung.
        {task === "P" && " Chỉ xét các cửa sổ có đủ bốn bước dự báo."}
      </p>}
      {flags && <details>
        <summary>Điểm mặt đường và vật thể lân cận</summary>
        <p>Trong {count(flags.road_available)} cặp ước lượng được mặt đường, số hộp chứa điểm sát đường
          thay đổi từ {flags.v6.road} ở V6 xuống {flags.v7_trial.road} ở V7.
          Trong {count(flags.paired)} cặp có cả hai dự đoán, số hộp chứa điểm của vật thể lân cận
          là {flags.v6.neighbor} và {flags.v7_trial.neighbor}. Đây là dấu hiệu cần kiểm tra.</p>
      </details>}
    </section>
  );
}

function rateWidth(value: number, total: number) {
  return (100 * value / total) + "%";
}

interface StudioCase {
  instance_token: string;
  scene_token: string;
  scene: string;
  range: number[];
  reference_source: string;
}

function CaseExplorer() {
  const [selected, setSelected] = useState(cases[0]);
  const [task, setTask] = useState<"I" | "T" | "P">("I");
  const [catalog, setCatalog] = useState<StudioCase[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/research", {signal: controller.signal})
      .then(response => response.ok ? response.json() : null)
      .then(data => { if (Array.isArray(data?.cases)) setCatalog(data.cases); })
      .catch(() => { /* The archived results also work without a Studio server. */ });
    return () => controller.abort();
  }, []);
  const match = catalog.find(c => c.reference_source === "lidar_qc" && c.scene === selected.scene &&
    c.instance_token === selected.track && c.range[0] === selected.a && c.range[1] === selected.b);
  const rows = frames.filter(row => row.case === selected.id && row.task === task);
  const demo = overview.demo_interpolation;
  return (
    <section aria-labelledby="examples">
      <div className="heading">
        <h2 id="examples">{overview.demo_cases} ca LiDAR đã kiểm tra</h2>
        <select aria-label="Kết quả theo tác vụ" value={task} onChange={e => setTask(e.target.value as typeof task)}>
          <option value="I">Nội suy</option><option value="P">Dự báo</option><option value="T">Bám scan +1</option>
        </select>
      </div>
      <p>Với mốc sạch, V6 và V7 cùng đạt {demo.v6}/{demo.valid} khung nội suy chấm được
        trên {demo.total} vị trí tuyển chọn.</p>
      <div className="explorer">
        <div className="case-list" role="group" aria-label="Chọn ca">
          {cases.map(c => <button key={c.id} aria-pressed={selected.id === c.id} onClick={() => setSelected(c)}>
            <span>{c.id}</span>{c.title}
          </button>)}
        </div>
        <div className="case-detail">
          <div className="heading">
            <h3>{selected.title} <small>· {selected.scene} · F{selected.a}–{selected.b}</small></h3>
            {match && <a href={"/studio.html#/scenes/" + encodeURIComponent(match.scene_token) + "?mode=guide"}>
              Mở ca trong Studio ↗
            </a>}
          </div>
          {selected.outside_inclusive.map(([a,b]) => <p key={a}>Ngoài cảnh F{a}–{b}. Hai đoạn được chấm riêng.</p>)}
          <div className="scroll">
            <table>
              <thead><tr><th>Khung</th><th>Mốc</th><th>V6</th><th>V7 thử</th><th>Tâm (m)</th><th>Yaw (°)</th><th>IoU 3D</th></tr></thead>
              <tbody>{rows.map(row => {
                const metrics = task === "I" ? row.v7_trial : row.v6;
                return <tr key={row.left + "-" + row.frame}>
                  <th scope="row">F{row.frame}</th><td>{row.left} → {row.right}</td>
                  {!row.valid ? <td colSpan={5}>Thiếu tham chiếu</td> : <>
                    {[row.v6, row.v7_trial].map((arm, i) =>
                      <td key={i} className={arm.pass ? "pass" : "loss"}>{arm.pass ? "Đạt" : arm.emitted ? "Trượt" : "Thiếu hộp"}</td>)}
                    <td>{measure(metrics.center)}</td><td>{measure(metrics.yaw)}</td><td>{measure(metrics.iou)}</td>
                  </>}
                </tr>;
              })}</tbody>
            </table>
          </div>
          <p className="caption">Sai số tâm, hướng và IoU theo cấu hình pilot · {task === "I" ? "V7 nội suy" : task === "P" ? "V6 dự báo từ hai mốc lịch sử" : "V6 với scan mới"}.</p>
          {!match && <p className="caption">Cần bộ demo QC tương ứng để mở ca này trong Studio.</p>}
        </div>
      </div>
    </section>
  );
}

function Research() {
  const { V10, V11 } = research.automatic_vehicle_top1;
  const qc = limits.reference_assisted_qc;
  return <section aria-labelledby="research">
    <h2 id="research">Kết quả nghiên cứu V8–V11</h2>
    <div className="research">
      <div>
        <h3>Tự chọn ứng viên đầu tiên</h3>
        <p>Trên {V11.n} vị trí xe, V7 đạt {V11.before} hộp, V10 đạt {V10.after} và V11 đạt {V11.after}.
          V11 sửa đúng {V11.rescued} hộp nhưng làm sai {V11.broken} hộp đã đúng. Studio vẫn cần người duyệt.</p>
      </div>
      <div>
        <h3>Sau QC có đối chiếu đáp án</h3>
        <p>Số hộp đạt trên {count(qc.valid)} vị trí nội suy dài</p>
        <div className="stages">{[results.L.v7_trial, qc.V8_quality, qc.V9_cluster, qc.V10, qc.V11].map((n,i) =>
          <span key={i}>V{i+7}{i ? " QC" : ""}<b>{n}</b></span>)}</div>
      </div>
    </div>
    <p className="note">Nhóm chưa kiểm chứng trên tập dữ liệu độc lập. Thời gian tiết kiệm so với CVAT chưa đo.</p>
  </section>;
}

function Dashboard() {
  return <>
    <header><nav>
      <a href="/"><Logo /></a>
      <a className="studio" href="/studio.html#/">Mở Studio ↗</a>
    </nav></header>
    <main>
      <div className="intro">
        <div className="eyebrow">nuScenes mini · Kết quả hồi cứu</div>
        <h1>Benchmark LiDAR</h1>
        <p>{overview.scored_tracks}/{overview.indexed_tracks} vật thể có kết quả chấm.
          Mỗi hộp cần đạt cả tiêu chí hình học và độ sát điểm LiDAR.</p>
      </div>
      <Comparison />
      <CaseExplorer />
      <Research />
    </main>
  </>;
}

createRoot(document.getElementById("root")!).render(<Dashboard />);
