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
            alt="Minh họa nghiên cứu xe SUV kiểu dáng VF 9 gắn cụm cảm biến trên nóc trên tuyến phố đô thị ban ngày"
            fetchPriority="high"
            decoding="async"
          />
        </div>

        <div
          id="hero-3d-stage"
          className="hero-3d-stage vf9-webgl-stage"
          role="region"
          aria-label="Sân khấu 3D minh họa xe SUV kiểu dáng VF 9 trên phố đô thị và quét LiDAR"
        >
          <div id="hero-3d-fallback" className="hero-3d-fallback vf9-fallback" hidden>
            <p>
              <strong>Chế độ minh họa tĩnh (WebGL không khả dụng):</strong> 5 phân cảnh nghiên cứu —{" "}
              <code>01 Phố nắng &amp; VF 9</code> → <code>02 Quét LiDAR &amp; 6 Cam</code> →{" "}
              <code>03 Mưa ướt &amp; Ca khó</code> → <code>04 Hệ tọa độ BEV</code> →{" "}
              <code>05 Câu chuyện dự án</code>.
            </p>
            <svg
              viewBox="0 0 640 88"
              role="img"
              aria-label="Sơ đồ tóm tắt quỹ đạo hộp xe Global F0, F2, F4"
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
          Cụm cảm biến minh họa
        </div>

        <div id="vf9-beat-rail" className="vf9-beat-rail" role="navigation" aria-label="Các phân cảnh cuộn 3D">
          <button type="button" className="vf9-beat-btn is-active" data-beat-index="0" aria-current="step">
            01 · Phố nắng &amp; VF 9
          </button>
          <button type="button" className="vf9-beat-btn" data-beat-index="1">
            02 · Quét LiDAR &amp; 6 Cam
          </button>
          <button type="button" className="vf9-beat-btn" data-beat-index="2">
            03 · Mưa ướt &amp; Ca khó
          </button>
          <button type="button" className="vf9-beat-btn" data-beat-index="3">
            04 · Hệ tọa độ BEV
          </button>
          <button type="button" className="vf9-beat-btn" data-beat-index="4">
            05 · Câu chuyện dự án
          </button>
        </div>

        <div
          id="vf9-stage-telemetry"
          className="vf9-stage-telemetry"
          aria-label="Điều khiển mốc khung hình BEV"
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
            Phát chuyển động
          </button>
          <span id="hero-stage-status" className="hero-stage-status" aria-live="polite">
            F0 · Sẵn sàng trong hệ Global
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
              Gán nhãn cùng một xe qua nhiều khung hình LiDAR
            </h1>
            <p className="vf9-hero-lead">Kiểm đúng vật thể, chỉnh hộp 3D và bàn giao từng cảnh cho reviewer.</p>
            <p className="vf9-scroll-cue">Cuộn ↓</p>
          </article>

          <article className="vf9-beat-card" data-scroll-beat="1" data-active="false" aria-hidden="true">
            <p className="vf9-beat-kicker">02 · Quét LiDAR &amp; 6 Cam</p>
            <h2>Mốc đã rà soát sinh đề xuất nháp giữa các khung hình</h2>
            <p>
              LiDAR quét 360° đo khoảng cách 3D và tự động bị che khuất bởi thân xe thu thập, vỉa hè, mặt tiền
              phố; 6 camera cố định minh họa góc nhìn hiệu chuẩn <code>scene-0103 F0</code>.
            </p>
            <div className="vf9-sensor-layer-selector" role="group" aria-label="Chọn lớp cảm biến hiển thị">
              <button
                type="button"
                className="vf9-layer-btn is-active"
                data-sensor-layer="both"
                aria-pressed="true"
              >
                Cả hai
              </button>
              <button type="button" className="vf9-layer-btn" data-sensor-layer="lidar" aria-pressed="false">
                Chỉ LiDAR
              </button>
              <button type="button" className="vf9-layer-btn" data-sensor-layer="camera" aria-pressed="false">
                Chỉ Camera
              </button>
            </div>
            <div className="vf9-cam-selector" role="group" aria-label="Chọn góc phủ camera minh họa">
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
            <p className="vf9-beat-kicker">03 · Mưa ướt &amp; Ca khó</p>
            <h2>Mô phỏng đường mưa ướt khi rà soát ca khó và tách lớp 3D</h2>
            <p>
              Mặt đường phản chiếu vũng nước minh họa trực quan bối cảnh ca khó (không phải tuyên bố độ bền thời
              tiết). LiDAR cung cấp hình học 3D để căn hộp, còn RGB chỉ bổ sung khi có ảnh hợp lệ.
            </p>
            <div className="vf9-legend-pills" aria-label="Thành phần minh họa 3D">
              <span className="vf9-legend-pill is-cyan">Đo khoảng cách 3D (LiDAR)</span>
              <span className="vf9-legend-pill">Đám mây điểm thưa</span>
              <span className="vf9-legend-pill is-amber">Hộp đề xuất nháp</span>
            </div>
          </article>

          <article className="vf9-beat-card" data-scroll-beat="3" data-active="false" aria-hidden="true">
            <p className="vf9-beat-kicker">04 · Hệ tọa độ BEV</p>
            <h2>Bù chuyển động xe thu thập trong hệ tọa độ Global</h2>
            <p>
              Tách riêng xe thu thập dữ liệu khỏi xe mục tiêu đang gán nhãn: hai mốc xác nhận (<code>F0</code>,{" "}
              <code>F4</code>) kẹp đoạn nội suy <code>F1–F3</code>, còn dự báo tiến chỉ dùng lịch sử đã duyệt
              tới mốc cắt <code>F4</code> hoặc giữ nguyên (<code>Hold</code>).
            </p>
            <div className="vf9-legend-pills" aria-label="Chú giải hộp 3D BEV">
              <span className="vf9-legend-pill is-cyan">F0, F4 · Mốc xác nhận</span>
              <span className="vf9-legend-pill is-amber">F1–F3 · Đề xuất nội suy</span>
              <span className="vf9-legend-pill is-amber">F5–F6 · Dự báo tiến (sau F4)</span>
            </div>
          </article>

          <article className="vf9-beat-card" data-scroll-beat="4" data-active="false" aria-hidden="true">
            <p className="vf9-beat-kicker">05 · Câu chuyện dự án</p>
            <h2>Tổng quan kỹ thuật và lối vào hệ thống N1-02B</h2>
            <p>
              Cuộn tiếp để xem cách đặt mốc, kết quả thử nghiệm trên <code>nuScenes v1.0-mini</code> và những
              tình huống cần người gán nhãn kiểm tra.
            </p>
          </article>
        </div>
      </div>
    </div>
  );
}
