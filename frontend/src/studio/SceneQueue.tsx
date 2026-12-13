import { BarChartOutlined, BookOutlined, PlusOutlined, SearchOutlined, DownOutlined } from "@ant-design/icons";
import { useEffect, useReducer, useState } from "react";
import { api, type Scene, type Batch } from "./api";
import { showToast } from "./state.js";
import { SceneTable } from "./SceneTable";
import { ImportDialogs } from "./ImportDialogs";
import { ResearchCases } from "./ResearchCases";

const statuses = [
  ["all", "All statuses"],
  ["todo", "Not started"],
  ["pre_labeled", "Pre-labeled"],
  ["in_labeling", "Annotating"],
  ["in_qa", "Pending review"],
  ["rework", "Changes requested"],
  ["approved", "Approved"],
  ["exported", "Exported"],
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
          ? `Loaded ${count} sample scenes and ${res.prelabels?.imported || 0} proposals.`
          : "Sample scenes are already listed.",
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
            <h1>Choose a practice scene</h1>
            <p>
              Open a scene to view it or select <strong>Start</strong> to claim it and annotate.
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
              <BookOutlined /> Guide
            </button>
            <button
              type="button"
              className="btn btn-primary"
              aria-expanded={panel === "import"}
              aria-controls="queue-add"
              onClick={() => setPanel(panel === "import" ? null : "import")}
            >
              <PlusOutlined /> Add data
            </button>
          </div>
        </header>
        <section className="queue-help demo-guide" id="queue-guide" hidden={panel !== "guide"}>
          <h2>Interpolate from either end</h2>
          <ol>
            <li>
              Choose a saved anchor <b>●</b> or a reference anchor <b>◆</b>. For a proposal <b>▸</b>, inspect it and press{" "}
              <kbd>K</kbd> to confirm. In a blank scene, press <kbd>N</kbd>, drag from rear to front, then press{" "}
              <kbd>K</kbd>.
            </li>
            <li>
              Keep the same ID. Move at least two frames forward or back. If no box appears, press{" "}
              <kbd>K</kbd> to open a draft. Align it with LiDAR and press <kbd>K</kbd> to save.
            </li>
            <li>
              With automatic interpolation enabled, inspect every box <b>▪</b> between the anchors. Use <kbd>Delete</kbd> to delete the selected box and <kbd>Ctrl</kbd> + <kbd>Z</kbd> to undo.
            </li>
          </ol>
        </section>
        <section className="queue-help" id="queue-add" hidden={panel !== "import"}>
          <h2>Add data</h2>
          <div className="queue-import">
            <p>
              <strong>nuScenes</strong> · Folder on the Studio host containing <code>samples/</code> and{" "}
              <code>v1.0-mini/scene.json</code>.
            </p>
            <p>
              <strong>JSON</strong> · Studio or nuScenes predictions with frame, ID and box geometry.
            </p>
          </div>
          <div className="queue-header-actions">
            <button onClick={() => open("#dialog-ingest")} id="btn-open-ingest" className="btn btn-sm">
              Open nuScenes folder
            </button>
            <button
              onClick={() => open("#dialog-prelabels")}
              id="btn-open-prelabels-batch"
              className="btn btn-sm"
            >
              Import proposal JSON
            </button>
            <button onClick={loadSample} id="btn-load-sample" className="btn btn-sm">
              Create sample scenes
            </button>
          </div>
        </section>
        <ResearchCases />
        <section className="scene-browser" aria-label="Scene list">
          <div className="queue-toolbar">
            <label className="queue-search">
              <SearchOutlined />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                id="filter-search"
                type="search"
                aria-label="Find scene"
                placeholder="Search scenes or descriptions"
              />
            </label>
            <select
              aria-label="Filter by status"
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
              aria-label="Filter by batch"
              id="filter-batch"
              value={batch}
              onChange={(e) => setBatch(e.target.value)}
            >
              <option value="all">All batches</option>
              {batches.map((b) => (
                <option key={b.batch_id} value={b.batch_id}>
                  {b.name} ({b.done_count}/{b.scene_count})
                </option>
              ))}
            </select>
          </div>
          {error ? (
            <div className="empty-state" role="alert">
              <p>Could not load scenes.</p>
              <button className="btn" onClick={refresh}>
                Retry
              </button>
            </div>
          ) : !loaded ? (
            <p className="empty-state" role="status">
              Loading scenes…
            </p>
          ) : empty ? (
            <div id="queue-empty" className="empty-state">
              <h2>No scenes yet</h2>
              <p>Create three sample scenes or open a nuScenes folder under Add data.</p>
              <button onClick={loadSample} id="btn-empty-sample" type="button" className="btn btn-primary">
                Create sample scenes
              </button>
            </div>
          ) : (
            <SceneTable scenes={scenes} role={role} />
          )}
          {loaded && !error && (
            <footer className="queue-count">
              <span role="status">
                {scenes.length} scenes{filtered ? " matching" : ""}
              </span>
              {filtered && (
                <button className="reset-filters" type="button" onClick={reset}>
                  Clear filters
                </button>
              )}
            </footer>
          )}
        </section>
        <details className="results">
          <summary>
            <BarChartOutlined /> nuScenes results · 5 scenes <DownOutlined />
          </summary>
          <h3>An early second anchor improves center estimates</h3>
          <p>
            G05 compared predicted and reference centers at frame 4 across 82 challenging segments. Shorter bars indicate lower error.
          </p>
          <div>
            Frame 0 only <meter min={0} max={21} value={20.56}></meter> 20,56 m
          </div>
          <div>
            Frames 0 and 2 <meter min={0} max={21} value={1.76}></meter> 1,76 m
          </div>
          <p>
            Median error fell. Of 82 segments, 79 improved, two worsened and one tied. In 35 segments, error remained at least 2 m. Check turns and braking before confirmation.
          </p>
          <small>The study used nuScenes mini reference anchors. Annotation time has yet to be measured.</small>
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
