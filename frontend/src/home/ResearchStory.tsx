import { BenchmarkResults } from "./BenchmarkResults";

export function ResearchStory() {
  return (
    <article className="story-chapters" aria-label="EgoFlow research">
      <section className="story-chapter" id="chapter-problem">
        <div>
          <p className="story-label">01 · Introduction</p>
          <h2>One vehicle across multiple frames</h2>
          <p>
            Even a parked car moves across the screen as the sensor vehicle passes. Drawing a new 3D box at each frame means adjusting its center, size and heading repeatedly.
          </p>
          <p>
            In EgoFlow, annotators mark a few keyframes and review the proposed boxes. We tested whether two anchors could keep the box on the same object throughout a sequence.
          </p>
        </div>
        <figure className="story-strip" aria-label="The same vehicle in five consecutive frames">
          <div>
            <b>F0</b>
            <i></i>
          </div>
          <div>
            <b>F1</b>
            <i></i>
          </div>
          <div>
            <b>F2</b>
            <i></i>
          </div>
          <div>
            <b>F3</b>
            <i></i>
          </div>
          <div>
            <b>F4</b>
            <i></i>
          </div>
          <figcaption>Each frame has a different viewpoint.</figcaption>
        </figure>
      </section>
      <section className="story-chapter" id="chapter-method">
        <div>
          <p className="story-label">02 · Method</p>
          <h2>Two anchors for one vehicle</h2>
          <p>
            An annotator confirms boxes with the same ID at F0 and F4. EgoFlow transforms both into global coordinates using the sensor vehicle’s pose, interpolates over time and maps each box back into the local LiDAR frame.
          </p>
          <p>
            Auto mode can use a Hermite curve for turns and fall back to linear interpolation when the heading is unreliable. Annotators check three orthographic views and add a keyframe where the box drifts.
          </p>
        </div>
        <figure className="anchor-story">
          <ol>
            <li>
              <strong>F0</strong>
              <span>car-001</span>
              <small>Manual anchors</small>
            </li>
            <li className="draft">
              <strong>F1–F3</strong>
              <span>car-001</span>
              <small>Three interpolated boxes</small>
            </li>
            <li>
              <strong>F4</strong>
              <span>car-001</span>
              <small>Manual anchors</small>
            </li>
          </ol>
          <figcaption>
            The anchors can be drawn in either order. Intermediate boxes remain drafts. Forecasts extend at most four frames or two seconds beyond the last anchor, capped by the anchor interval.
          </figcaption>
        </figure>
      </section>
      <section className="story-chapter" id="chapter-data">
        <div>
          <p className="story-label">03 · Interpolation results</p>
          <h2>How often did all 15 frames pass?</h2>
          <p>
            We evaluated 71 intervals on nuScenes mini. Each pair of reference anchors spans 16 steps. All 15 intermediate boxes must pass center, heading, 3D overlap and LiDAR support checks.
          </p>
        </div>
        <figure className="audit-story">
          <table>
            <caption>Pre-V12 audit · 1,065 positions</caption>
            <thead>
              <tr>
                <th scope="col">Version</th>
                <th scope="col">Boxes passed</th>
                <th scope="col">Segments passed</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">V7</th>
                <td>357</td>
                <td>1/71</td>
              </tr>
              <tr>
                <th scope="row">V8 QC</th>
                <td>369</td>
                <td>1/71</td>
              </tr>
              <tr>
                <th scope="row">V9 QC</th>
                <td>398</td>
                <td>1/71</td>
              </tr>
              <tr>
                <th scope="row">V10 QC</th>
                <td>417</td>
                <td>1/71</td>
              </tr>
              <tr>
                <th scope="row">V11 QC</th>
                <td>426</td>
                <td>1/71</td>
              </tr>
            </tbody>
          </table>
          <figcaption>
            V8–V11 review used reference labels. These are offline research results. The only fully passing segment was Z39, a stationary vehicle.
          </figcaption>
        </figure>
      </section>
      <BenchmarkResults />
      <section className="story-chapter" id="chapter-limitations">
        <div>
          <p className="story-label">05 · Limitations</p>
          <h2>When do two anchors fall short?</h2>
          <p>
            The same endpoints can describe different braking or turning times. During occlusion, a box can fit the visible surface yet drift from the center or switch to a nearby vehicle.
          </p>
        </div>
        <div>
          <p>
            <strong>Observability.</strong> Of 71 segments, 16 lacked a reference in at least one frame. Another 16 had all references but missed a prediction. Of the rest, 35 failed geometry and three failed point support.
          </p>
          <p>
            <strong>Evaluation scope.</strong> The research anchors came from reference labels. A timed user study is still needed to compare editing effort with CVAT.
          </p>
        </div>
      </section>
      <section className="story-chapter" id="chapter-conclusion">
        <div>
          <p className="story-label">06 · Conclusion</p>
          <h2>Add an anchor where motion changes</h2>
        </div>
        <div>
          <p>
            A second anchor reduced center error for most F4 forecasts. Long intervals still require frame-by-frame review, especially when a vehicle brakes, turns or reappears.
          </p>
          <p>
            Place two anchors, find the largest drift and correct that frame. Check the ID against camera images. If LiDAR cannot support a box, leave it unconfirmed.
          </p>
          <a className="home-btn home-btn-primary" href="/studio.html#/">
            Open Studio
          </a>
        </div>
      </section>
    </article>
  );
}
