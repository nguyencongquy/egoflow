import { useEffect, useState } from "react";

interface Benchmark {
  windows: number;
  tracks: number;
  scenes: number;
  scored: number;
  medians: [number, number];
  outcomes: [number, number, number];
  large: number;
  examples: { window: string; baseline: number; f2: number }[];
}

const { format } = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function BenchmarkResults() {
  const [data, setData] = useState<Benchmark>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const request = new AbortController();
    fetch("/home/paired-f4.json", { signal: request.signal })
      .then((response) => {
        if (!response.ok) throw new Error("Benchmark unavailable");
        return response.json();
      })
      .then(setData)
      .catch(() => {
        if (!request.signal.aborted) setFailed(true);
      });
    return () => request.abort();
  }, []);

  return (
    <section className="story-chapter result-chapter" id="chapter-evidence">
      <div>
        <p className="story-label">04 · Kết quả dự đoán tiến</p>
        <h2>Thêm mốc F2 giúp dự đoán F4 ra sao?</h2>
        <p>
          Trong một thử nghiệm riêng, F4 là khung cần dự đoán. Nhóm đo khoảng cách từ tâm dự đoán tới tâm tham
          chiếu của cùng vật thể tại F4, khi chỉ có F0 và khi có thêm F2. Sai số trung vị càng thấp càng tốt.
        </p>
        <p id="benchmark-counts">
          {data
            ? `${data.windows} cửa sổ · ${data.tracks} track · ${data.scenes} cảnh nuScenes mini`
            : "Đang tải số liệu đối chứng…"}
        </p>
        <p id="benchmark-coverage">{data && `${data.scored} cửa sổ có đối chứng F4.`}</p>
      </div>
      <p id="benchmark-status" role="status" hidden={!!data}>
        {failed ? "Chưa tải được số liệu đối chứng." : "Đang tải kết quả…"}
      </p>
      {data && (
        <div id="benchmark-results">
          {["Chỉ F0", "F0 + F2"].map((label, i) => (
            <div className="result-bar" key={label}>
              <span>{label}</span>
              <strong>{format(data.medians[i])} m</strong>
              <meter min={0} max={25} value={data.medians[i]} title="Sai số tâm trung vị tại F4, mét">
                {data.medians[i]}
              </meter>
            </div>
          ))}
          <p id="benchmark-outcomes">
            {data.outcomes[0]} tốt hơn · {data.outcomes[1]} xấu hơn · {data.outcomes[2]} hòa. {data.large} ca
            vẫn lệch ít nhất 2 m.
          </p>
          <div className="story-examples">
            {["W061", "W018"].map((id) => {
              const sample = data.examples.find((item) => item.window === id);
              return (
                sample && (
                  <p key={id}>
                    <b>
                      {id} · {id === "W061" ? "Bám tốt hơn" : "Vẫn lệch lớn"}
                    </b>
                    <strong data-example={id}>
                      {format(sample.baseline)} → {format(sample.f2)} m
                    </strong>
                  </p>
                )
              );
            })}
          </div>
          <small>
            Nguồn số liệu · Phong, <a href="/home/paired-f4.json">tóm tắt đối chứng từng cửa sổ F4</a>.
          </small>
        </div>
      )}
    </section>
  );
}
