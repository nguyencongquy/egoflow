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

const { format } = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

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
        <p className="story-label">04 · Forward prediction</p>
        <h2>How much does a second anchor at F2 help?</h2>
        <p>
          We predicted the center of the same object at F4 twice, first using only F0 and then using F0 and F2. A lower median distance to the reference center indicates a better forecast.
        </p>
        <p id="benchmark-counts">
          {data
            ? `${data.windows} windows · ${data.tracks} track · ${data.scenes} nuScenes mini scenes`
            : "Loading baseline results…"}
        </p>
        <p id="benchmark-coverage">{data && `${data.scored} windows with paired F4 results.`}</p>
      </div>
      <p id="benchmark-status" role="status" hidden={!!data}>
        {failed ? "Could not load baseline results." : "Loading results…"}
      </p>
      {data && (
        <div id="benchmark-results">
          {["F0 only", "F0 + F2"].map((label, i) => (
            <div className="result-bar" key={label}>
              <span>{label}</span>
              <strong>{format(data.medians[i])} m</strong>
              <meter min={0} max={25} value={data.medians[i]} title="Median center error at F4 in meters">
                {data.medians[i]}
              </meter>
            </div>
          ))}
          <p id="benchmark-outcomes">
            {data.outcomes[0]} improved · {data.outcomes[1]} worse · {data.outcomes[2]} tied. {data.large} cases still have at least 2 m of error.
          </p>
          <div className="story-examples">
            {["W061", "W018"].map((id) => {
              const sample = data.examples.find((item) => item.window === id);
              return (
                sample && (
                  <p key={id}>
                    <b>
                      {id} · {id === "W061" ? "Improved tracking" : "Large residual error"}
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
            Source · Phong, <a href="/home/paired-f4.json">paired results for each F4 window</a>.
          </small>
        </div>
      )}
    </section>
  );
}
