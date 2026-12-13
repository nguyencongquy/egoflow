import { useState } from "react";
import { ArrowRightOutlined } from "@ant-design/icons";
import { api, type Scene } from "./api";
import { formatStatus, showToast } from "./state.js";

function SceneRow({ scene, role }: { scene: Scene; role: string }) {
  const [starting, setStarting] = useState(false);
  const canClaim = ["todo", "pre_labeled", "rework"].includes(scene.status);
  const claim = canClaim && role === "labeler";
  const label =
    scene.status === "in_qa" && ["reviewer", "admin"].includes(role) ? "Approve" : claim ? "Start" : "Open";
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
          {recommended ? "Practice · compare six cameras" : scene.description || scene.scene_token}
        </span>
        {scene.open_issues > 0 && (
          <span className="scene-issues">
            {scene.open_issues} open issues{scene.open_blockers > 0 && ` · ${scene.open_blockers} blocking issues`}
          </span>
        )}
      </td>
      <td className="scene-status">
        <span className="status-pill" data-status={scene.status}>
          {formatStatus(scene.status)}
        </span>
      </td>
      <td data-label="Frames" className="tabular">
        {scene.frame_count}
      </td>
      <td data-label="Objects / Boxes" className="tabular">
        {scene.track_count} / {scene.box_count}
      </td>
      <td data-label="Assigned to" className="scene-assignee">
        {scene.assignee || "Unassigned"}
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
          {starting ? "Claiming…" : label} <ArrowRightOutlined />
        </button>
      </td>
    </tr>
  );
}

export function SceneTable({ scenes, role }: { scenes: Scene[]; role: string }) {
  if (!scenes.length)
    return <p className="empty-state">No matches. Try a different search or filter.</p>;
  return (
    <div id="queue-table-wrap">
      <table className="data-table" aria-label="Practice scenes">
        <thead>
          <tr>
            {["Scene", "Status", "Frames", "Objects / Boxes", "Assigned to", "Actions"].map((title) => (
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
