import { segments, quality, batchPreview } from "./editorState";
import { formatElapsed } from "./state.js";
import { StatusBadges } from "./StatusBadges";

export function BatchPreview() {
  const data = batchPreview.useSnapshot();
  return (
    <div id="batch-preview-box" className="batch-preview-box tabular" hidden={!data}>
      {data && (
        <>
          <strong>
            Preview: {data.affected_box_count} draft box(es) in {data.affected_track_ids.length} track(s)
          </strong>
          <span>
            Matched segments: {data.matched_segment_ids.length} · Preserved anchors:{" "}
            {data.preserved_keyframe_count}
          </span>
          {data.affected_track_ids.length > 0 && (
            <span className="muted-text">
              Vật thể: {data.affected_track_ids.slice(0, 8).join(", ")}
              {data.affected_track_ids.length > 8 && "…"}
            </span>
          )}
          {data.skipped_needs_categorization_count > 0 && (
            <span className="sev-warning">
              Skipped {data.skipped_needs_categorization_count} box(es) needing class.
            </span>
          )}
        </>
      )}
    </div>
  );
}

export function SegmentLists() {
  const view = segments.useSnapshot();
  if (!view) return null;
  return (
    <>
      <div id="reid-section" className="qa-section" hidden={!view.candidates.length}>
        <div className="qa-section-head">
          <strong>Re-ID Candidates</strong>
          <span id="reid-count" className="muted-text tabular">
            {view.candidates.length}
          </span>
        </div>
        <ul id="reid-list" className="qa-list">
          {view.candidates.map((c, i) => (
            <li key={i} className="qa-item" onClick={() => view.jump(c.track_id, c.frame_index)}>
              <div className="qa-item-head">
                <span className="sev-warning">
                  {c.track_id} ↔ {c.target_track_id}
                </span>
                <span className="tabular">F{c.frame_index}</span>
              </div>
              <span className="muted-text">{c.reason}</span>
              {view.editable && (
                <div className="seg-actions-row" onClick={(e) => e.stopPropagation()}>
                  {c.kind === "reentry_fragment" && (
                    <button
                      type="button"
                      className="btn btn-xs btn-primary"
                      onClick={() => view.resolve(c, "merge")}
                    >
                      Merge
                    </button>
                  )}
                  <button type="button" className="btn btn-xs" onClick={() => view.resolve(c, "keep_separate")}>
                    Keep Separate
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
      <div id="intermediate-section" className="qa-section" hidden={!view.intermediate.length}>
        <div className="qa-section-head">
          <strong>Intermediate Objects</strong>
          <span id="intermediate-count" className="muted-text tabular">
            {view.intermediate.length}
          </span>
        </div>
        <ul id="intermediate-list" className="qa-list">
          {view.intermediate.map((item) => (
            <li
              key={item.track_id}
              className="qa-item"
              onClick={() => view.jump(item.track_id, item.first_frame)}
            >
              <div className="qa-item-head">
                <span className="tabular">{item.track_id}</span>
                <span className="tabular">
                  F{item.first_frame}–F{item.last_frame}
                </span>
              </div>
              <span className="muted-text">
                {item.nuscenes_category} · {item.box_count} frame(s) · {formatElapsed(item.elapsed_s)}
              </span>
            </li>
          ))}
        </ul>
      </div>
      <div className="qa-section">
        <div className="qa-section-head">
          <strong>Risk-Ranked Segments</strong>
          <span id="segments-summary-label" className="muted-text tabular">
            {view.unreviewed} / {view.list.length}
          </span>
        </div>
        <ul id="segment-list" className="qa-list">
          {!view.list.length && <li className="qa-item muted-text">No track segments yet.</li>}
          {view.list.map((seg) => {
            const risk = Number(seg.risk_score || 0);
            const sev = risk >= 0.6 ? "sev-error" : risk >= 0.35 ? "sev-warning" : "sev-info";
            const probability =
              seg.est_pass_prob_095 != null
                ? `P95 ${(seg.est_pass_prob_095 * 100).toFixed(0)}%`
                : seg.calibration_support || "uncalibrated";
            const frame = seg.suggested_review_frame ?? seg.start_frame;
            const jump = () => view.jump(seg.track_id, frame);
            return (
              <li
                key={`${seg.track_id}:${seg.start_frame}:${seg.end_frame}`}
                className="qa-item"
                onClick={jump}
              >
                <div className="qa-item-head">
                  <span className="tabular">
                    {seg.track_id} · F{seg.start_frame}–F{seg.end_frame}
                  </span>
                  <span className={`${sev} tabular`}>risk {risk.toFixed(2)}</span>
                </div>
                <div className="seg-meta-row tabular">
                  <span>{seg.native_category}</span>
                  <span>
                    Δt {Number(seg.span_s || 0).toFixed(1)}s · {probability}
                  </span>
                </div>
                <div className="badge-row">
                  <StatusBadges item={seg} />
                </div>
                {!!seg.risk_reasons?.length && (
                  <span className="muted-text">{seg.risk_reasons.join(", ")}</span>
                )}
                <div className="seg-actions-row" onClick={(e) => e.stopPropagation()}>
                  <button type="button" className="btn btn-xs" onClick={jump}>
                    Review F{frame}
                  </button>
                  {view.editable && seg.needs_review && !seg.needs_categorization && (
                    <button type="button" className="btn btn-xs btn-ok" onClick={() => view.accept(seg)}>
                      Accept
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      </div>
    </>
  );
}

export function QualityLists() {
  const view = quality.useSnapshot();
  if (!view) return null;
  return (
    <>
      <div className="qa-section">
        <div className="qa-section-head">
          <strong>QA Issues</strong>
          <span id="qa-issues-count" className="muted-text tabular">
            {view.issues.filter((i) => i.status === "open").length} open
          </span>
        </div>
        <ul id="qa-issue-list" className="qa-list">
          {!view.issues.length && <li className="qa-item muted-text">No QA issues logged.</li>}
          {view.issues.map((issue) => (
            <li
              key={issue.issue_id}
              className="qa-item"
              onClick={() => view.jump(issue.frame_index, issue.track_id)}
            >
              <div className="qa-item-head">
                <span className={`sev-${issue.severity}`}>
                  {issue.severity} · {issue.issue_type}
                </span>
                <span className="tabular">F{issue.frame_index}</span>
              </div>
              <span>{issue.comment}</span>
              {issue.track_id && <span className="muted-text tabular">Track: {issue.track_id}</span>}
              <div className="prop-row" onClick={(e) => e.stopPropagation()}>
                <button
                  type="button"
                  className="btn btn-xs"
                  onClick={() => view.update(issue.issue_id, issue.status === "open" ? "resolved" : "open")}
                >
                  {issue.status === "open" ? "Resolve" : "Reopen"}
                </button>
                {issue.status === "open" ? (
                  <button
                    type="button"
                    className="btn btn-xs"
                    onClick={() => view.update(issue.issue_id, "wontfix")}
                  >
                    Wontfix
                  </button>
                ) : (
                  <span className="muted-text">{issue.status}</span>
                )}
              </div>
            </li>
          ))}
        </ul>
      </div>
      <div className="qa-section">
        <div className="qa-section-head">
          <strong>Auto-QC Checks</strong>
          <span id="qc-warnings-count" className="muted-text tabular">
            {view.warnings.length}
          </span>
        </div>
        <details id="research-review-units" hidden={!view.groups.length}>
          <summary>Gom cảnh báo theo đoạn</summary>
          <ul id="research-review-list" className="qa-list">
            {view.groups.map((unit, i) => (
              <li key={i} className="qa-item">
                <button
                  type="button"
                  className="btn btn-xs"
                  onClick={() => view.jump(unit.representative_frame_index, unit.track_id)}
                >
                  F{unit.start_frame_index}–F{unit.end_frame_index} · {unit.warning_count} lỗi ·{" "}
                  {unit.track_id || "Cảnh"}
                </button>
              </li>
            ))}
          </ul>
        </details>
        <ul id="qc-warning-list" className="qa-list">
          {!view.warnings.length && (
            <li className="qa-item muted-text">All label-free Auto-QC checks clear.</li>
          )}
          {view.warnings.map((w, i) => (
            <li key={i} className="qa-item" onClick={() => view.jump(w.frame_index, w.track_id)}>
              <div className="qa-item-head">
                <span className={`sev-${w.severity}`}>
                  {w.severity} · {w.code}
                </span>
                <span className="tabular">F{w.frame_index}</span>
              </div>
              <span>{w.message}</span>
              {w.track_id && <span className="muted-text">Track {w.track_id} · QC tự động</span>}
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}
