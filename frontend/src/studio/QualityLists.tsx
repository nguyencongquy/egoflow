import { useState } from "react";
import { ArrowRightOutlined, PlusOutlined, RadarChartOutlined } from "@ant-design/icons";
import { quality, trackRows } from "./editorState";

const titles: Record<string, string> = {
  coverage_gap_no_sensor: "Missing sensor data",
  short_track: "Track too short",
  unreviewed_prelabel: "Unreviewed proposal",
  needs_categorization: "Unclassified",
  unconfirmed_coarse_class: "Confirm provisional class",
  unknown_visibility: "Unknown visibility",
  size_drift: "Incorrect size",
  speed_jump: "Abrupt speed change",
  yaw_jump: "Abrupt heading change",
  box_overlap: "Overlapping boxes",
  low_lidar_points: "Few LiDAR points in box",
  box_fit: "Poor fit",
  heading: "Wrong heading",
  class_error: "Wrong class",
  missing_object: "Missing object",
  false_positive: "Extra object",
  id_switch: "ID switch",
  other: "Other",
};

const severityLabels: Record<string, string> = {
  blocker: "Blocking", error: "Error", minor: "Minor", warning: "Warning", info: "Notice",
};

function Severity({ level }: { level: string }) {
  const tone = ["blocker", "error"].includes(level) ? "review-error" : level === "info" ? "" : "review-warn";
  return <b className={tone}>{severityLabels[level] || level}</b>;
}

type QualityView = NonNullable<ReturnType<typeof quality.useSnapshot>>;

export function QualityLists() {
  const view = quality.useSnapshot();
  return view && <QualityQueue key={view.scene} view={view} />;
}

function QualityQueue({ view }: { view: QualityView }) {
  const selected = trackRows.useValue(rows => rows?.selected);
  const [checking, setChecking] = useState(false);
  const [choice, setFilter] = useState("all");
  const filter = choice === "groups" && !view.groups.length ? "all" : choice;
  const open = view.issues.filter(i => i.status === "open");
  const closed = view.issues.filter(i => i.status !== "open");
  const issues = filter === "issues" ? [...open, ...closed] : open;
  const warnings = filter === "important" ? view.warnings.filter(w => w.severity !== "info") : view.warnings;
  const showIssues = filter === "issues" || (filter === "all" && !!open.length);
  const grouped = filter === "groups" && !!view.groups.length;
  const jump = (track: string | undefined, frame: number) => (
    <button className="review-jump" type="button" title={track} onClick={() => view.jump(track, frame)}>
      <strong>{track ? view.names.get(track) || track : "Overview"}</strong>
      <span>Go to F{frame} <ArrowRightOutlined /></span>
    </button>
  );
  async function checkPoints() {
    setChecking(true);
    try {
      await view.checkPoints();
      setFilter("all");
    } finally {
      setChecking(false);
    }
  }
  return (
    <>
      <div className="review-toolbar">
        <select aria-label="Filter QC results" value={filter}
          onChange={e => setFilter(e.target.value)}>
          <option value="all">Needs review ({open.length + view.warnings.length})</option>
          <option value="issues">Reported ({view.issues.length})</option>
          <option value="auto">Automatic ({view.warnings.length})</option>
          <option value="important">Issues and warnings</option>
          {!!view.groups.length && <option value="groups">By segment ({view.groups.length})</option>}
        </select>
        <button id="btn-new-issue" type="button" className="btn btn-primary" onClick={view.report}>
          <PlusOutlined /> Report issue
        </button>
      </div>
      <div className="review-body" key={filter}>
        {showIssues && (
          <>
            <div className="review-label">
              <strong>Reported issues</strong>
              <span id="qa-issues-count">{open.length} open</span>
            </div>
            <ul id="qa-issue-list" className="qa-list">
              {!issues.length && <li className="track-empty">No issues reported.</li>}
              {issues.map(issue => (
                <li key={issue.issue_id} data-current={!!issue.track_id && selected === issue.track_id}>
                  {jump(issue.track_id, issue.frame_index)}
                  <div className="review-meta">
                    <strong>{titles[issue.issue_type] || issue.issue_type}</strong>
                    <Severity level={issue.severity} />
                  </div>
                  <span className="issue-comment">{issue.comment}</span>
                  <div className="review-actions">
                    {issue.status === "open" ? (
                      <>
                        <button type="button" className="btn" onClick={() => view.update(issue.issue_id, "wontfix")}>Dismiss</button>
                        <button type="button" className="btn" onClick={() => view.update(issue.issue_id, "resolved")}>Resolved</button>
                      </>
                    ) : (
                      <>
                        <span>{issue.status === "resolved" ? "Resolved" : "Dismissed"}</span>
                        <button type="button" className="btn" onClick={() => view.update(issue.issue_id, "open")}>Reopen</button>
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
        {filter !== "issues" && (
          <>
            <div className="review-label">
              <strong>{grouped ? "By segment" : "Auto"} · <span id="qc-warnings-count">{grouped ? view.groups.length : warnings.length}</span></strong>
              <button id="btn-run-qc-points" type="button" className="btn" disabled={checking} onClick={checkPoints}>
                <RadarChartOutlined /> {checking ? "Checking…" : "LiDAR check"}
              </button>
            </div>
            {grouped ? (
              <ul id="research-review-list" className="qa-list">
                {view.groups.map((unit, i) => (
                  <li key={i} data-current={!!unit.track_id && selected === unit.track_id}>
                    {jump(unit.track_id, unit.representative_frame_index)}
                    <div className="review-meta">
                      <span>
                        F{unit.start_frame_index}{unit.end_frame_index !== unit.start_frame_index && "–F" + unit.end_frame_index}
                        {" · "}{unit.warning_count} warnings
                      </span>
                      <Severity level={unit.severity} />
                    </div>
                    <span>{unit.codes.map(code => titles[code] || code).join(", ")}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <ul id="qc-warning-list" className="qa-list">
                {!warnings.length && <li className="track-empty">No matching warnings.</li>}
                {warnings.map(w => (
                  <li key={[w.track_id, w.frame_index, w.code, w.message].join(":")}
                    data-current={!!w.track_id && selected === w.track_id}>
                    {jump(w.track_id, w.frame_index)}
                    <div className="review-actions">
                      <details className="review-details">
                        <summary>{titles[w.code] || w.code}</summary>
                        <div><strong>{w.code}</strong>{w.message}</div>
                      </details>
                      <Severity level={w.severity} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </>
  );
}
