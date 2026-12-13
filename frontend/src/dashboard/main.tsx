import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Logo } from "../Logo";
import replay from "../../../dashboard-data/studio-replay.json";
import overview from "../../../dashboard-data/overview.json";
import results from "../../../dashboard-data/algorithm-comparison.json";
import ground from "../../../dashboard-data/ground-segmentation.json";
import limits from "../../../dashboard-data/research-limitations.json";
import cases from "../../../dashboard-data/demo-cases.json";
import frames from "../../../dashboard-data/per-frame-results.json";
import research from "../../../research/v8_v11_metrics.json";
import "./dashboard.css";

const tasks = {
  I: "Standard interpolation", L: "16-step interpolation", P: "Forecast +1 to +4", T: "Tracking with scan +1",
  clean: "Clean anchors", noise: "Noisy anchors", gross: "2 m lateral offset", Inoise: "Noisy-anchor interpolation",
};
const count = (n: number) => n.toLocaleString("en-US");
const rate = (n: number) => n.toLocaleString("en-US", { style: "percent", maximumFractionDigits: 1 });
const measure = (n: number | null) => n?.toLocaleString("en-US", { maximumFractionDigits: 3 }) ?? "—";

function Comparison() {
  const [task, setTask] = useState<keyof typeof tasks>("I");
  const score = results[task];
  const net = score.rescued - score.broken;
  const whole = task === "I" || task === "L" || task === "P" ? limits.whole_windows[task] : null;
  const flags = task === "I" || task === "L" || task === "noise" ? ground[task] : null;
  return (
    <section aria-labelledby="comparison">
      <div className="heading">
        <h2 id="comparison">Frame comparison</h2>
        <select aria-label="Test" value={task} onChange={e => setTask(e.target.value as keyof typeof tasks)}>
          {Object.entries(tasks).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </div>
      <div className="comparison" aria-live="polite">
        <div>
          <p>{count(score.valid)} / {count(score.total)} positions with valid references</p>
          {[score.v6, score.v7_trial].map((value, i) => (
            <div className="bar" key={i}>
              <b>{i ? "Experimental V7" : "V6"}</b>
              <span>{count(value)} boxes passed</span>
              <strong>{rate(value / score.valid)}</strong>
              <div className="track"><div style={{width: rateWidth(value, score.valid)}} /></div>
            </div>
          ))}
        </div>
        <div className="change">
          <p>Net change in passing boxes</p>
          <strong className={net < 0 ? "loss" : ""}>{net > 0 ? "+" : ""}{net}</strong>
          <div><b>{score.rescued}</b> new passes</div>
          <div><b className="loss">{score.broken}</b> regressions</div>
        </div>
      </div>
      {whole && <p className="note">
        <b>Full segments passed</b> · V6 passed {whole.v6}/{whole.n}, V7 passed {whole.v7_trial}/{whole.n}. In total, {whole.fully_scored} segments have references at every frame.
        {task === "P" && " Only windows with all four forecast steps are included."}
      </p>}
      {flags && <details>
        <summary>Ground and nearby objects</summary>
        <p>Across {count(flags.road_available)} pairs with ground estimates, the number of boxes containing near-ground points changed from {flags.v6.road} in V6 to {flags.v7_trial.road} in V7. Across {count(flags.paired)} pairs with both predictions, the counts for points from nearby objects were {flags.v6.neighbor} and {flags.v7_trial.neighbor}. These flags require review.</p>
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
  const pair = replay[task];
  const comparison = {
    I: "Auto interpolation vs. LiDAR refinement at each intermediate frame",
    P: "Constant velocity vs. one-step prediction without a new scan",
    T: "Constant velocity vs. one-step tracking with a new scan",
  }[task];
  return (
    <section aria-labelledby="examples">
      <div className="heading">
        <h2 id="examples">{overview.demo_cases} reviewed LiDAR cases</h2>
        <select aria-label="Results by task" value={task} onChange={e => setTask(e.target.value as typeof task)}>
          <option value="I">Interpolation</option><option value="P">Forecast</option><option value="T">Tracking with scan +1</option>
        </select>
      </div>
      <div className="replay">
        <p><strong>Studio replay</strong> · {comparison} · {pair.n} paired frames</p>
        <div>
          <span>Mean 3D IoU <b>{pair.before_iou.toFixed(3)} → {pair.after_iou.toFixed(3)}</b></span>
          <span>Mean center error <b>{(pair.before_xyz * 100).toFixed(2)} → {(pair.after_xyz * 100).toFixed(2)} cm</b></span>
        </div>
      </div>
      <p>Separate research comparison · V6 vs. V7{task === "I" && " · 51 of 53 frames have valid references"}</p>
      <div className="explorer">
        <div className="case-list" role="group" aria-label="Select case">
          {cases.map(c => <button key={c.id} aria-pressed={selected.id === c.id} onClick={() => setSelected(c)}>
            <span>{c.id}</span>{c.title}
          </button>)}
        </div>
        <div className="case-detail">
          <div className="heading">
            <h3>{selected.title} <small>· {selected.scene} · F{selected.a}–{selected.b}</small></h3>
            {match && <a href={"/studio.html#/scenes/" + encodeURIComponent(match.scene_token) + "?mode=guide"}>
              Open in Studio ↗
            </a>}
          </div>
          {selected.outside_inclusive.map(([a,b]) => <p key={a}>Outside at F{a}–{b}. The two segments are scored separately.</p>)}
          <div className="scroll">
            <table>
              <thead><tr><th>Frame</th><th>Anchor</th><th>V6</th><th>V7 trial</th><th>Center (m)</th><th>Yaw (°)</th><th>IoU 3D</th></tr></thead>
              <tbody>{rows.map(row => {
                const metrics = task === "I" ? row.v7_trial : row.v6;
                return <tr key={row.left + "-" + row.frame}>
                  <th scope="row">F{row.frame}</th><td>{row.left} → {row.right}</td>
                  {!row.valid ? <td colSpan={5}>No reference</td> : <>
                    {[row.v6, row.v7_trial].map((arm, i) =>
                      <td key={i} className={arm.pass ? "pass" : "loss"}>{arm.pass ? "Pass" : arm.emitted ? "Fail" : "Missing box"}</td>)}
                    <td>{measure(metrics.center)}</td><td>{measure(metrics.yaw)}</td><td>{measure(metrics.iou)}</td>
                  </>}
                </tr>;
              })}</tbody>
            </table>
          </div>
          <p className="caption">Center error, yaw error and IoU for the selected method · {task === "I" ? "V7 interpolation" : task === "P" ? "V6 forecast using two past anchors" : "V6 with a new scan"}.</p>
          {!match && <p className="caption">Load the matching QC demo to open this case in Studio.</p>}
        </div>
      </div>
    </section>
  );
}

function Research() {
  const { V10, V11 } = research.automatic_vehicle_top1;
  const qc = limits.reference_assisted_qc;
  return <section aria-labelledby="research">
    <h2 id="research">V8–V11 research results</h2>
    <div className="research">
      <div>
        <h3>Automatic top-ranked selection</h3>
        <p>Across {V11.n} vehicle positions, V7 passed {V11.before} boxes, V10 passed {V10.after} and V11 passed {V11.after}. V11 corrected {V11.rescued} boxes but introduced errors in {V11.broken} previously correct boxes. Review is still required.</p>
      </div>
      <div>
        <h3>After reference-assisted review</h3>
        <p>Boxes passing across {count(qc.valid)} long-range interpolation positions</p>
        <div className="stages">{[results.L.v7_trial, qc.V8_quality, qc.V9_cluster, qc.V10, qc.V11].map((n,i) =>
          <span key={i}>V{i+7}{i ? " QC" : ""}<b>{n}</b></span>)}</div>
      </div>
    </div>
    <p className="note">Independent validation and a timed comparison with CVAT are still pending.</p>
  </section>;
}

function Dashboard() {
  return <>
    <header><nav>
      <a href="/"><Logo /></a>
      <a className="studio" href="/studio.html#/">Open Studio ↗</a>
    </nav></header>
    <main>
      <div className="intro">
        <div className="eyebrow">Nguyen Cong Quy · nuScenes mini · Retrospective evaluation</div>
        <h1>LiDAR benchmark</h1>
        <p>{overview.scored_tracks}/{overview.indexed_tracks} objects evaluated. Each box must pass both geometry and point-support checks.</p>
      </div>
      <Comparison />
      <CaseExplorer />
      <Research />
    </main>
  </>;
}

createRoot(document.getElementById("root")!).render(<Dashboard />);
