import { useState } from "react";
import { ArrowRightOutlined } from "@ant-design/icons";
import { api, type Scene } from "./api";
import { formatStatus, showToast } from "./state.js";

function SceneRow({ scene, role }: { scene: Scene; role: string }) {
  const [starting, setStarting] = useState(false);
  const canClaim = ["todo", "pre_labeled", "rework"].includes(scene.status);
  const claim = canClaim && role === "labeler";
  const label =
    scene.status === "in_qa" && ["reviewer", "admin"].includes(role) ? "Duyệt" : claim ? "Bắt đầu" : "Mở";
  const recommended = scene.name === "scene-0916";
  const open = () => {
    location.hash = `#/scenes/${encodeURIComponent(scene.scene_token)}`;
  };
  async function start() {
    if (claim) {
      setStarting(true);
      try {
        await api.transitionWorkflow(scene.scene_token, { action: "claim", base_revision: scene.revision });
      } catch (error) {
        showToast(error instanceof Error ? error.message : String(error), "error");
        return;
      } finally {
        setStarting(false);
      }
    }
    open();
  }

  return (
    <tr className={recommended ? "recommended-scene" : ""}>
      <td className="scene-title">
        <button type="button" className="scene-name-btn" onClick={open}>
          {scene.name}
        </button>
        <span className="scene-desc-sub">
          {recommended ? "Gợi ý thực hành · đối chiếu 6 camera" : scene.description || scene.scene_token}
        </span>
        {scene.open_issues > 0 && (
          <span className="scene-issues">
            {scene.open_issues} lỗi đang mở{scene.open_blockers > 0 && ` · ${scene.open_blockers} lỗi chặn`}
          </span>
        )}
      </td>
      <td className="scene-status">
        <span className="status-pill" data-status={scene.status}>
          {formatStatus(scene.status)}
        </span>
      </td>
      <td data-label="Số khung" className="tabular">
        {scene.frame_count}
      </td>
      <td data-label="Vật thể / Hộp" className="tabular">
        {scene.track_count} / {scene.box_count}
      </td>
      <td data-label="Phụ trách" className="scene-assignee">
        {scene.assignee || "Chưa nhận"}
      </td>
      <td className="scene-action">
        <button
          type="button"
          aria-label={`${label} · ${scene.name}`}
          disabled={starting}
          aria-busy={starting}
          onClick={start}
          className={claim || scene.status === "in_qa" ? "btn btn-primary" : "btn"}
        >
          {starting ? "Đang nhận…" : label} <ArrowRightOutlined />
        </button>
      </td>
    </tr>
  );
}

export function SceneTable({ scenes, role }: { scenes: Scene[]; role: string }) {
  if (!scenes.length)
    return <p className="empty-state">Không có cảnh phù hợp. Hãy thử từ khóa hoặc bộ lọc khác.</p>;
  return (
    <div id="queue-table-wrap">
      <table className="data-table" aria-label="Các cảnh thực hành">
        <thead>
          <tr>
            {["Cảnh", "Trạng thái", "Số khung", "Vật thể / Hộp", "Phụ trách", "Thao tác"].map((title) => (
              <th key={title} scope="col">
                {title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody id="queue-tbody">
          {scenes.map((scene) => (
            <SceneRow key={scene.scene_token} scene={scene} role={role} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
