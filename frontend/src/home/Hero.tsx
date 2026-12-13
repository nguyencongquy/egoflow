import { useEffect } from "react";
import { mountVf9ScrollHero } from "./vf9_scroll_hero.js";

export function Hero() {
  useEffect(() => {
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    let hero: ReturnType<typeof mountVf9ScrollHero> | undefined;
    function stop() {
      hero?.destroy();
      hero = undefined;
      document.body.dataset.staticHero = "true";
    }
    function start() {
      if (hero || motion.matches) return;
      delete document.body.dataset.staticHero;
      try {
        hero = mountVf9ScrollHero({ heroVariant: "v4" });
      } catch {
        stop();
        document.getElementById("hero-3d-fallback")!.hidden = false;
      }
    }
    const change = () => (motion.matches ? stop() : start());
    start();
    window.addEventListener("pageshow", start);
    window.addEventListener("pagehide", stop);
    motion.addEventListener("change", change);
    return () => {
      window.removeEventListener("pageshow", start);
      window.removeEventListener("pagehide", stop);
      motion.removeEventListener("change", change);
      stop();
    };
  }, []);

  return (
    <div id="vf9-scroll-track" className="vf9-scroll-track">
      <div
        id="vf9-sticky-stage"
        className="vf9-sticky-stage"
        data-active-beat="0"
        data-scrolled-past-hero="false"
      >
        <div id="vf9-twilight-backdrop" className="vf9-twilight-backdrop" aria-hidden="true">
          <div className="vf9-sky-plane"></div>
          <div className="vf9-horizon-plane"></div>
          <div className="vf9-distant-ground"></div>
        </div>

        <div id="vf9-blossom-accent" className="vf9-blossom-accent" aria-hidden="true"></div>

        <div id="vf9-poster-layer" className="vf9-poster-layer">
          <img
            id="vf9-poster-img"
            src="/home/assets/vf9/vf9_poster_v4.png"
            className="vf9-poster-img"
            alt="A VF 9–style SUV with roof sensors on a city street"
            fetchPriority="high"
            decoding="async"
          />
        </div>

        <div
          id="hero-3d-stage"
          className="hero-3d-stage vf9-webgl-stage"
          role="region"
          aria-label="Interactive 3D street scene with a VF 9–style SUV and LiDAR scan"
        >
          <div id="hero-3d-fallback" className="hero-3d-fallback vf9-fallback" hidden>
            <p>
              <strong>Static preview (WebGL unavailable)</strong> Five scenes{" "}
              <code>01 City street &amp; VF 9</code> → <code>02 LiDAR &amp; six cameras</code> →{" "}
              <code>03 Rain &amp; occlusion</code> → <code>04 Bird’s-eye view</code> →{" "}
              <code>05 Project overview</code>.
            </p>
            <svg
              viewBox="0 0 640 88"
              role="img"
              aria-label="Global vehicle box positions at F0, F2 and F4"
              style={{ display: "block", inlineSize: "100%", blockSize: "auto", marginTop: "0.45rem" }}
            >
              <rect
                x="4"
                y="4"
                width="632"
                height="80"
                rx="8"
                fill="#131924"
                stroke="rgba(148, 163, 184, 0.28)"
              />
              <path
                d="M 132 50 Q 205 32 278 32 M 362 32 Q 435 32 508 40"
                fill="none"
                stroke="#2dd4bf"
                strokeWidth="2"
                strokeDasharray="5 4"
              />
              <rect
                x="48"
                y="34"
                width="84"
                height="32"
                rx="5"
                fill="rgba(45, 212, 191, 0.16)"
                stroke="#2dd4bf"
                strokeWidth="1.8"
              />
              <text
                x="90"
                y="54"
                textAnchor="middle"
                fill="#99f6e4"
                fontSize="12"
                fontFamily="ui-monospace, monospace"
              >
                F0 Global
              </text>
              <rect
                x="278"
                y="16"
                width="84"
                height="32"
                rx="5"
                fill="rgba(245, 158, 11, 0.16)"
                stroke="#f59e0b"
                strokeWidth="1.8"
              />
              <text
                x="320"
                y="36"
                textAnchor="middle"
                fill="#fde68a"
                fontSize="12"
                fontFamily="ui-monospace, monospace"
              >
                F1–F3
              </text>
              <rect
                x="508"
                y="24"
                width="84"
                height="32"
                rx="5"
                fill="rgba(45, 212, 191, 0.16)"
                stroke="#2dd4bf"
                strokeWidth="1.8"
              />
              <text
                x="550"
                y="44"
                textAnchor="middle"
                fill="#99f6e4"
                fontSize="12"
                fontFamily="ui-monospace, monospace"
              >
                F4 Cutoff
              </text>
            </svg>
          </div>
        </div>

        <div id="vf9-research-badge" className="vf9-research-badge">
          Illustrative sensor rig
        </div>

        <div id="vf9-beat-rail" className="vf9-beat-rail" role="navigation" aria-label="3D scene navigation">
          <button type="button" className="vf9-beat-btn is-active" data-beat-index="0" aria-current="step">
            01 · City street &amp; VF 9
          </button>
          <button type="button" className="vf9-beat-btn" data-beat-index="1">
            02 · LiDAR &amp; six cameras
          </button>
          <button type="button" className="vf9-beat-btn" data-beat-index="2">
            03 · Rain &amp; occlusion
          </button>
          <button type="button" className="vf9-beat-btn" data-beat-index="3">
            04 · Bird’s-eye view
          </button>
          <button type="button" className="vf9-beat-btn" data-beat-index="4">
            05 · Project overview
          </button>
        </div>

        <div
          id="vf9-stage-telemetry"
          className="vf9-stage-telemetry"
          aria-label="Bird’s-eye view playback"
        >
          <button
            id="btn-hero-f0"
            type="button"
            className="hero-pill is-active"
            data-hero-frame="0"
            aria-pressed="true"
          >
            F0
          </button>
          <button id="btn-hero-f2" type="button" className="hero-pill" data-hero-frame="2" aria-pressed="false">
            F2
          </button>
          <button id="btn-hero-f4" type="button" className="hero-pill" data-hero-frame="4" aria-pressed="false">
            F4
          </button>
          <button id="btn-hero-toggle-play" type="button" className="hero-pill hero-play-btn">
            Play motion
          </button>
          <span id="hero-stage-status" className="hero-stage-status" aria-live="polite">
            F0 · Ready in global coordinates
          </span>
        </div>

        <div className="vf9-beat-overlays">
          <article
            className="vf9-beat-card vf9-beat-hero is-active"
            data-scroll-beat="0"
            data-active="true"
            aria-hidden="false"
          >
            <h1 id="home-hero-title" tabIndex={-1}>
              Track one vehicle across LiDAR frames
            </h1>
            <p className="vf9-hero-lead">Check object identity, adjust 3D boxes and submit each scene for review.</p>
            <p className="vf9-scroll-cue">Scroll ↓</p>
          </article>

          <article className="vf9-beat-card" data-scroll-beat="1" data-active="false" aria-hidden="true">
            <p className="vf9-beat-kicker">02 · LiDAR &amp; six cameras</p>
            <h2>Confirmed anchors generate draft boxes between frames</h2>
            <p>
              A rotating LiDAR measures distance in 3D. The car body, curbs and buildings block some rays. Six cameras illustrate the calibrated views. <code>scene-0103 F0</code>.
            </p>
            <div className="vf9-sensor-layer-selector" role="group" aria-label="Select sensor layers">
              <button
                type="button"
                className="vf9-layer-btn is-active"
                data-sensor-layer="both"
                aria-pressed="true"
              >
                Both
              </button>
              <button type="button" className="vf9-layer-btn" data-sensor-layer="lidar" aria-pressed="false">
                LiDAR only
              </button>
              <button type="button" className="vf9-layer-btn" data-sensor-layer="camera" aria-pressed="false">
                Cameras only
              </button>
            </div>
            <div className="vf9-cam-selector" role="group" aria-label="Select a camera field of view">
              <button
                type="button"
                className="vf9-cam-btn is-active"
                data-cam-channel="CAM_FRONT"
                aria-pressed="true"
              >
                CAM_FRONT
              </button>
              <button
                type="button"
                className="vf9-cam-btn"
                data-cam-channel="CAM_FRONT_LEFT"
                aria-pressed="false"
              >
                CAM_FRONT_LEFT
              </button>
              <button
                type="button"
                className="vf9-cam-btn"
                data-cam-channel="CAM_FRONT_RIGHT"
                aria-pressed="false"
              >
                CAM_FRONT_RIGHT
              </button>
              <button
                type="button"
                className="vf9-cam-btn"
                data-cam-channel="CAM_BACK_LEFT"
                aria-pressed="false"
              >
                CAM_BACK_LEFT
              </button>
              <button
                type="button"
                className="vf9-cam-btn"
                data-cam-channel="CAM_BACK_RIGHT"
                aria-pressed="false"
              >
                CAM_BACK_RIGHT
              </button>
              <button type="button" className="vf9-cam-btn" data-cam-channel="CAM_BACK" aria-pressed="false">
                CAM_BACK
              </button>
            </div>
            <p id="vf9-cam-readout" className="vf9-cam-readout" aria-live="polite">
              CAM_FRONT · +0.6° · HFOV 65.1°
            </p>
          </article>

          <article className="vf9-beat-card" data-scroll-beat="2" data-active="false" aria-hidden="true">
            <p className="vf9-beat-kicker">03 · Rain &amp; occlusion</p>
            <h2>Inspect a wet road and separate the 3D layers</h2>
            <p>
              The wet street illustrates difficult viewing conditions. LiDAR defines box geometry. Camera images help confirm the object when available.
            </p>
            <div className="vf9-legend-pills" aria-label="3D layers">
              <span className="vf9-legend-pill is-cyan">3D ranging (LiDAR)</span>
              <span className="vf9-legend-pill">Sparse point cloud</span>
              <span className="vf9-legend-pill is-amber">Proposed box</span>
            </div>
          </article>

          <article className="vf9-beat-card" data-scroll-beat="3" data-active="false" aria-hidden="true">
            <p className="vf9-beat-kicker">04 · Bird’s-eye view</p>
            <h2>Compensate for sensor motion in global coordinates</h2>
            <p>
              Separate the sensor vehicle from the target. Two confirmed anchors (<code>F0</code>,{" "}
              <code>F4</code>) bound the interpolation interval <code>F1–F3</code>. Forecasts use only the confirmed history through <code>F4</code> or hold the last position (<code>Hold</code>).
            </p>
            <div className="vf9-legend-pills" aria-label="Bird’s-eye view legend">
              <span className="vf9-legend-pill is-cyan">F0, F4 · Confirmed anchors</span>
              <span className="vf9-legend-pill is-amber">F1–F3 · Interpolated drafts</span>
              <span className="vf9-legend-pill is-amber">F5–F6 · Forecasts after F4</span>
            </div>
          </article>

          <article className="vf9-beat-card" data-scroll-beat="4" data-active="false" aria-hidden="true">
            <p className="vf9-beat-kicker">05 · Project overview</p>
            <h2>EgoFlow technical overview</h2>
            <p>
              Scroll to explore keyframes, results on <code>nuScenes v1.0-mini</code> and cases that need human review.
            </p>
          </article>
        </div>
      </div>
    </div>
  );
}
