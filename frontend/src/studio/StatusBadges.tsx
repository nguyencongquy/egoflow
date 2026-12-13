import { inspection, type LabelStatus, sceneMetrics } from "./editorState";

export function StatusBadges({ item, showSource = true }: { item: LabelStatus; showSource?: boolean }) {
  const review = item.review_state;
  const badge =
    item.source === "preview"
      ? ["draft", "Xem trước"]
      : item.needs_categorization || review === "needs_categorization"
        ? ["needs-class", "Chưa phân lớp"]
        : item.source === "keyframe" || review === "confirmed"
          ? ["anchor", "Mốc"]
          : review === "reviewed_accepted"
            ? ["reviewed", "Đã duyệt"]
            : ["draft", "Cần duyệt"];
  return (
    <>
      {(showSource || !["keyframe", "preview"].includes(item.source ?? "") || badge[0] === "needs-class") && (
        <span className={`badge badge-${badge[0]}`}>{badge[1]}</span>
      )}
      {item.granularity === "detector_coarse" && <span className="badge badge-coarse">Lớp sơ bộ</span>}
      {item.granularity === "custom_unknown" && <span className="badge">Tùy chỉnh</span>}
      {item.has_sensor_coverage === false && <span className="badge badge-danger">Thiếu dữ liệu</span>}
      {item.interval_recommendation === "accept_interval" && (
        <span className="badge badge-reviewed">Gợi ý duyệt</span>
      )}
      {item.interval_recommendation === "request_keyframe" && item.suggested_review_frame != null && (
        <span className="badge badge-coarse">Thêm mốc F{item.suggested_review_frame}</span>
      )}
    </>
  );
}

export function InspectorBadges() {
  const box = inspection.useSnapshot();
  return box && <StatusBadges item={box} showSource={false} />;
}

export function Provenance() {
  const box = inspection.useSnapshot();
  if (!box) return null;
  return (
    <>
      {box.method_used && <div>Phương pháp · {box.method_used}</div>}
      {box.provenance?.fallback_reason && <div>Phương án dự phòng · {box.provenance.fallback_reason}</div>}
      {box.detector_track_id && <div>ID phát hiện · {box.detector_track_id}</div>}
      {!!box.source_anchors?.length && (
        <div>Mốc nguồn · {box.source_anchors.map((i) => `F${i}`).join(", ")}</div>
      )}
    </>
  );
}

export function SceneMetrics() {
  const rows = sceneMetrics.useSnapshot();
  return rows?.map((line) => <div key={line}>{line}</div>);
}
