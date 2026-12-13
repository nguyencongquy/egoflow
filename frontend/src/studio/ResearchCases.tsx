import { useEffect, useState } from "react";
import { researchData } from "./research-panel.js";

interface ResearchCase {
  scene_token: string;
  scene: string;
  title?: string;
  id?: string;
  range?: [number, number];
  profile: { range_seconds: number };
  anchors: number[];
  benchmark_anchors?: number[];
  outer_anchors?: number[];
  reference_source?: string;
}

const modes = {
  clean: ["Gán nhãn", "Hai cảnh dùng chung cho cả hai bộ demo, ban đầu chưa có hộp."],
  guide: [
    "Demo nghiên cứu",
    "Chọn một ca để kiểm tra mốc đầu trên LiDAR. Dùng Đề xuất khung kiểm tra trước khi đặt mốc tiếp theo.",
  ],
  benchmark: [
    "Đánh giá thuật toán",
    "Tính lại dự đoán và đối chiếu với nhãn tham chiếu trong cùng workspace.",
  ],
};

export function ResearchCases() {
  const [data, setData] = useState<{ clean: ResearchCase[]; cases: ResearchCase[] } | null>(null);
  const [mode, setMode] = useState<keyof typeof modes>("guide");
  const [legacy, setLegacy] = useState(false);
  useEffect(() => {
    void researchData.then(setData);
  }, []);
  if (!data) return null;
  const qc = data.cases.filter(c => c.reference_source === "lidar_qc");
  const original = data.cases.filter(c => c.reference_source !== "lidar_qc");
  const showLegacy = !qc.length || (legacy && original.length > 0);
  const list = mode === "clean" ? data.clean : showLegacy ? original : qc;
  const note = showLegacy && mode === "guide"
    ? "Nhãn gốc nuScenes. Kiểm tra các mốc có sẵn hoặc chọn Đánh giá thuật toán để thử Multi-Anchor ở ca 03 và 04."
    : modes[mode][1];
  return (
    <section id="research-entry" className="research-entry" aria-labelledby="research-entry-title">
      <h2 id="research-entry-title">Thực hành với dữ liệu nuScenes</h2>
      <div className="research-options">
        <nav aria-label="Chế độ thực hành" className="research-modes">
          {(["clean", "guide", "benchmark"] as const).map((key) => (
            <button
              type="button"
              key={key}
              data-research-mode={key}
              aria-pressed={key === mode}
              onClick={() => setMode(key)}
            >
              {modes[key][0]}
            </button>
          ))}
        </nav>
        {mode !== "clean" && (
          <div className="research-modes research-suites" role="group" aria-label="Bộ demo">
            {qc.length > 0 && (
              <button type="button" aria-pressed={!showLegacy} onClick={() => setLegacy(false)}>
                QC ({qc.length})
              </button>
            )}
            {original.length > 0 && (
              <button type="button" aria-pressed={showLegacy} onClick={() => setLegacy(true)}>
                Legacy ({original.length})
              </button>
            )}
          </div>
        )}
      </div>
      <p id="research-entry-note">{note}</p>
      <div id="research-cards" className="research-cards">
        {list.map((c) => (
          <a
            key={c.id || c.scene_token}
            className="research-card"
            href={`#/scenes/${encodeURIComponent(c.scene_token)}?mode=${mode}`}
          >
            <strong>
              {c.id && `${c.id.replace(/^legacy-/, "")} · `}
              {c.title || c.scene}
            </strong>
            <span>
              {c.range
                ? `${c.scene} · F${c.range[0]}–F${c.range[1]} · ${c.profile.range_seconds.toLocaleString("vi-VN", { maximumFractionDigits: 3 })} s · Mốc F${(mode === "benchmark" ? c.benchmark_anchors ?? c.anchors : c.anchors).join(", F")}`
                : "Bắt đầu từ hộp đầu tiên"}
            </span>
            {c.outer_anchors?.length === 2 && (
              <span className="research-extra">Multi-Anchor · thêm F{c.outer_anchors.join(" và F")}</span>
            )}
          </a>
        ))}
      </div>
    </section>
  );
}
