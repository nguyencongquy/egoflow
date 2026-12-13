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
}

const modes = {
  clean: ["Gán nhãn", "Cảnh thật, SQLite riêng, bắt đầu với 0 hộp."],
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
  useEffect(() => {
    void researchData.then(setData);
  }, []);
  if (!data) return null;
  const list = mode === "clean" ? data.clean : data.cases;
  return (
    <section id="research-entry" className="research-entry" aria-labelledby="research-entry-title">
      <h2 id="research-entry-title">Thực hành với dữ liệu nuScenes</h2>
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
      <p id="research-entry-note">{modes[mode][1]}</p>
      <div id="research-cards" className="research-cards">
        {list.map((c) => (
          <a
            key={c.id || c.scene_token}
            className="research-card"
            href={`#/scenes/${encodeURIComponent(c.scene_token)}?mode=${mode}`}
          >
            <strong>
              {c.id && `${c.id} · `}
              {c.title || c.scene}
            </strong>
            <span>
              {c.range
                ? `${c.scene} · F${c.range[0]}–F${c.range[1]} · ${c.profile.range_seconds.toLocaleString("vi-VN", { maximumFractionDigits: 3 })} s · Mốc F${(mode === "benchmark" ? c.benchmark_anchors ?? c.anchors : c.anchors).join(", F")}`
                : "Bắt đầu từ hộp đầu tiên"}
            </span>
          </a>
        ))}
      </div>
    </section>
  );
}
