import { useState } from "react";
import { ArrowRightOutlined, CheckOutlined, GroupOutlined } from "@ant-design/icons";
import { segments, quality, trackRows, type BatchPreview } from "./editorState";
import { formatElapsed } from "./state.js";
import { StatusBadges } from "./StatusBadges";

type SegmentView = NonNullable<ReturnType<typeof segments.useSnapshot>>;

function BatchForm({ view }: { view: SegmentView }) {
  const [category, setCategory] = useState("all");
  const [risk, setRisk] = useState("0.40");
  const [preview, setPreview] = useState<BatchPreview | null>(null);
  const [pending, setPending] = useState(false);
  const valid = risk !== "" && Number(risk) >= 0 && Number(risk) <= 1;
  async function run(apply: boolean) {
    if (!valid || pending || (apply && !preview?.affected_box_count)) return;
    setPending(true);
    try {
      setPreview(await view.review(category, Number(risk), apply ? preview! : undefined));
    } finally {
      setPending(false);
    }
  }
  return (
    <div className="batch-controls" aria-busy={pending}>
      <div className="field-grid-2">
        <label className="field-stack">
          Lớp vật thể
          <select
            id="batch-filter-class" value={category} disabled={pending}
            onChange={(e) => { setCategory(e.target.value); setPreview(null); }}
          >
            <option value="all">Tất cả lớp</option>
            {view.categories.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label className="field-stack">
          Rủi ro tối đa
          <input
            id="batch-filter-max-risk" type="number" min="0" max="1" step="any" value={risk}
            disabled={pending} aria-invalid={!valid}
            onChange={(e) => { setRisk(e.target.value); setPreview(null); }}
          />
        </label>
      </div>
      <div id="batch-preview-box" role="status">
        {!valid ? "Nhập mức rủi ro từ 0 đến 1." : pending ? "Đang xử lý…" : !preview
          ? "Xem trước để kiểm tra các hộp sẽ được duyệt."
          : (
            <>
              <strong>{preview.affected_box_count} hộp nháp · {preview.affected_track_ids.length} vật thể</strong>
              <span>{preview.matched_segment_ids.length} đoạn khớp · Giữ {preview.preserved_keyframe_count} mốc</span>
              {!!preview.blocked_untrusted_segments.length && (
                <span className="review-warn">{preview.blocked_untrusted_segments.length} đoạn chưa đủ điều kiện duyệt nhóm</span>
              )}
              {!!preview.skipped_needs_categorization_count && (
                <span>Bỏ qua {preview.skipped_needs_categorization_count} hộp chưa phân lớp</span>
              )}
              {!!preview.affected_track_ids.length && (
                <details>
                  <summary>Vật thể sẽ duyệt</summary>
                  {preview.affected_track_ids.map(id => view.names.get(id) || id).join(", ")}
                </details>
              )}
            </>
          )}
      </div>
      <div className="batch-btn-row">
        <button id="btn-batch-preview" type="button" className="btn" disabled={!valid || pending} onClick={() => run(false)}>
          Xem trước
        </button>
        <button id="btn-batch-apply" type="button" className="btn btn-primary"
          disabled={!view.editable || pending || !preview?.affected_box_count} onClick={() => run(true)}>
          Duyệt nhóm
        </button>
      </div>
    </div>
  );
}

function SegmentSuggestions({ view }: { view: SegmentView }) {
  const name = (id: string) => view.names.get(id) || id;
  return (
    <>
      {!!view.candidates.length && (
        <details id="reid-section" className="review-fold">
          <summary>Kiểm tra trùng ID · {view.candidates.length}</summary>
          <ul id="reid-list" className="qa-list">
            {view.candidates.map(c => (
              <li key={c.track_id + ":" + c.target_track_id + ":" + c.frame_index}>
                <button className="review-jump" type="button" onClick={() => view.jump(c.track_id, c.frame_index)}>
                  <strong>{name(c.track_id)} ↔ {name(c.target_track_id)}</strong>
                  <span>F{c.frame_index} <ArrowRightOutlined /></span>
                </button>
                <div className="review-actions">
                  <details className="review-details"><summary>Lý do</summary><div>{c.reason}</div></details>
                  {view.editable && (
                    <>
                      {c.kind === "reentry_fragment" && (
                        <button type="button" className="btn" onClick={() => view.resolve(c, "merge")}>Gộp</button>
                      )}
                      <button type="button" className="btn" onClick={() => view.resolve(c, "keep_separate")}>Giữ riêng</button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </details>
      )}
      {!!view.intermediate.length && (
        <details id="intermediate-section" className="review-fold">
          <summary>Vật thể trung gian · {view.intermediate.length}</summary>
          <ul id="intermediate-list" className="qa-list">
            {view.intermediate.map(item => (
              <li key={item.track_id}>
                <button className="review-jump" type="button" onClick={() => view.jump(item.track_id, item.first_frame)}>
                  <strong>{name(item.track_id)}</strong>
                  <span>F{item.first_frame}–F{item.last_frame} <ArrowRightOutlined /></span>
                </button>
                <span>{item.nuscenes_category} · {item.box_count} khung · {formatElapsed(item.elapsed_s)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}

export function SegmentLists() {
  const view = segments.useSnapshot();
  return view && <SegmentQueue key={view.scene} view={view} />;
}

function SegmentQueue({ view }: { view: SegmentView }) {
  const [filter, setFilter] = useState("all");
  const [batch, setBatch] = useState(false);
  const selected = trackRows.useSnapshot()?.selected;
  const list = view.list.filter(seg => filter === "all" ||
    (filter === "pending" ? seg.needs_review : (seg.risk_score ?? 0) >= 0.6));
  return (
    <>
      <div className="review-toolbar">
        {batch ? <strong>Duyệt theo nhóm</strong> : (
          <select aria-label="Lọc đoạn" value={filter} onChange={e => setFilter(e.target.value)}>
          <option value="all">Tất cả đoạn ({view.list.length})</option>
          <option value="pending">Cần duyệt ({view.unreviewed})</option>
          <option value="high">Rủi ro cao (≥ 0,6)</option>
          </select>
        )}
        <button type="button" className="btn" aria-expanded={batch} onClick={() => setBatch(!batch)}>
          {!batch && <GroupOutlined />} {batch ? "Đóng" : "Duyệt nhóm"}
        </button>
      </div>
      <div className="review-body" key={batch ? "batch" : filter}>
        {batch ? <BatchForm key={view.revision} view={view} /> : (
          <>
            <SegmentSuggestions view={view} />
            <ul id="segment-list" className="qa-list">
              {!list.length && <li className="track-empty">Không có đoạn phù hợp.</li>}
              {list.map(seg => {
                const risk = seg.risk_score ?? 0;
                const frame = seg.suggested_review_frame ?? seg.start_frame;
                const name = view.names.get(seg.track_id) || seg.track_id;
                return (
                  <li key={seg.track_id + ":" + seg.start_frame + ":" + seg.end_frame}
                    data-current={selected === seg.track_id}>
                    <button type="button" className="review-jump" onClick={() => view.jump(seg.track_id, frame)}
                      title={seg.track_id} aria-label={name + ", đến F" + frame}>
                      <strong>{name}</strong>
                      <span>Đến F{frame} <ArrowRightOutlined /></span>
                    </button>
                    <div className="review-meta">
                      <span>F{seg.start_frame}–F{seg.end_frame} · {seg.span_s.toFixed(1)} s</span>
                      <b className={risk >= 0.6 ? "review-error" : risk >= 0.35 ? "review-warn" : ""}>
                        Rủi ro {risk.toFixed(2)}
                      </b>
                    </div>
                    <div className="review-actions">
                      <details className="review-details">
                        <summary>{seg.needs_categorization ? "Chưa phân lớp" : !seg.needs_review ? "Đã duyệt"
                          : seg.interval_recommendation === "request_keyframe" ? "Gợi ý thêm mốc" : "Chi tiết đoạn"}</summary>
                        <div>
                          <div className="badge-row"><StatusBadges item={seg} /></div>
                          <span>{seg.native_category} · {seg.est_pass_prob_095 != null
                            ? "P95 " + (seg.est_pass_prob_095 * 100).toFixed(1) + "%"
                            : seg.calibration_support || "Chưa hiệu chuẩn"}</span>
                          <span>{seg.risk_reasons?.join(", ")}</span>
                        </div>
                      </details>
                      {view.editable && seg.needs_review && !seg.needs_categorization && (
                        <button type="button" className="btn accept-segment" onClick={() => view.accept(seg)}
                          aria-label={"Duyệt " + name + " từ F" + seg.start_frame + " đến F" + seg.end_frame}>
                          <CheckOutlined /> Duyệt
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          </>
        )}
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
          <strong>Lỗi đã báo</strong>
          <span id="qa-issues-count" className="muted-text tabular">
            {view.issues.filter((i) => i.status === "open").length} đang mở
          </span>
        </div>
        <ul id="qa-issue-list" className="qa-list">
          {!view.issues.length && <li className="qa-item muted-text">Chưa có báo lỗi.</li>}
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
                  {issue.status === "open" ? "Đã xử lý" : "Mở lại"}
                </button>
                {issue.status === "open" ? (
                  <button
                    type="button"
                    className="btn btn-xs"
                    onClick={() => view.update(issue.issue_id, "wontfix")}
                  >
                    Bỏ qua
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
          <strong>Kiểm tra tự động</strong>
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
            <li className="qa-item muted-text">Không có cảnh báo tự động.</li>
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
