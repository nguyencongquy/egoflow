# EgoFlow — 3D LiDAR annotation

**Nguyen Cong Quy · Computer vision and software engineering · English edition**

EgoFlow follows a selected object through LiDAR scans. An annotator places 3D boxes at keyframes. The software compensates for the sensor vehicle’s motion, estimates boxes in between, and suggests where to check the track. Six synchronized camera views help the annotator confirm identity and occlusion.

![EgoFlow home page with a 3D sensor vehicle](docs/home.png)

[Run the demo](#run-the-demo) · [Eight cases](docs/DEMO.md) · [Benchmark](docs/BENCHMARK_METHODOLOGY.md) · [Architecture](docs/PIPELINE.md) · [Research archive](research/README.md)

## My contribution to Team G05

I worked on EgoFlow from planning through implementation, interface design and evaluation. I focused on a practical question for annotators. When a vehicle turns between keyframes, how can we correct a box that misses the turn and still let the reviewer inspect the original estimate?

### Follow the implementation

| Stage | What I worked on | Where to look |
|---|---|---|
| Planning and architecture | I proposed separating automatic motion estimates from scan-based corrections and human review. I defined checks for accepting changes to the workflow. | [Design and review policy](docs/ALGORITHM_SELECTION.md) |
| Algorithm development | I built the integration between the motion models and Studio. I connected two-keyframe interpolation and one-step prediction to the annotation workflow. | [Studio adapter](backend/n1_02b/lidar_assist.py) · [Forecasting](backend/egoflow_lidar/v6.py#L98) |
| Algorithm refinement | I adapted scan-assisted fitting to adjust intermediate boxes using nearby LiDAR points. When scan support is insufficient, Studio can retain the baseline estimate. | [Box refinement](backend/egoflow_lidar/v7.py#L39) · [Interval fitting](backend/egoflow_lidar/v7.py#L151) |
| User interface | I added research case controls and revised the inspector, timeline and review panels. I developed the English interface for this edition. | [Controls](frontend/src/studio/ResearchControls.tsx) · [Inspector](frontend/src/studio/Inspector.tsx) · [Timeline](frontend/src/studio/Timeline.tsx) |
| Testing and evaluation | I built paired replays and dashboard comparisons for box overlap, center error and heading error. I checked for regressions on individual frames. | [Replay script](scripts/benchmark_studio_qc.py) · [Dashboard](frontend/src/dashboard/main.tsx) · [Tests](tests/studio/test_lidar_assist.py) |

### Why the distinction matters

For interpolation, Studio can use the scan recorded between two known keyframes. For a forecast, the next scan has yet to arrive. I evaluated these tasks separately to keep future observations out of the forecast. See the [scoring rules](docs/BENCHMARK_METHODOLOGY.md) and [paired results](docs/STUDIO_QC.csv).

Team G05 developed the original N1-02B project. This edition presents my contributions to that shared work. See [credits and data sources](docs/attribution.md).

## Run the demo

Install Python 3.10+, uv, Node.js 22.13+ and npm. Run from the repository root. For three synthetic scenes without external sensor data, use

```sh
python3 scripts/start_demo.py --sample
```

For the eight reviewed cases, eight original cases and two empty practice scenes, download [nuScenes mini](https://www.nuscenes.org/download) separately. The dataset root must contain `v1.0-mini/`, `samples/LIDAR_TOP/` and all six `samples/CAM_*/` folders. Stop the sample server first or specify a different port.

```sh
python3 scripts/start_demo.py --data /absolute/path/to/nuscenes-mini
```

Open [Home](http://127.0.0.1:58962/), [Studio](http://127.0.0.1:58962/studio.html#/) or [Benchmark](http://127.0.0.1:58962/dashboard.html). With data under `data/nuscenes-mini/`, omit `--data`. The launcher builds the web app and keeps labels in local SQLite files. Use `--demo artifacts/new-run` for a fresh workspace or `--port 58963` to run another instance.

## Evaluation

On **51 evaluable intermediate frames** across eight selected nuScenes mini cases, refining interpolated boxes against the current scan increased mean 3D IoU from **0.426 to 0.957**. Two additional positions lacked reference boxes. On nine one-step forecasts made before the next scan arrived, mean center error fell from **31.70 to 25.51 cm** against constant velocity.

These are retrospective development results. On a separate long-interval test, only 1 of 71 segments met all checks for all 15 intermediate boxes. No improvement in human annotation time has been established. [Read the scoring rules and results](docs/BENCHMARK_METHODOLOGY.md).

## Development

- [Python and SQLite](backend/README.md) handle ingestion, coordinate transforms, track edits, QC and export.
- [React, TypeScript and Three.js](frontend/README.md) provide the 3D editor, camera projections and evaluation dashboard.
- [Method selection](docs/ALGORITHM_SELECTION.md) explains which methods run in Studio and which remain experimental.

```sh
uv sync --project backend --extra lidar --frozen
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run build
uv run --project backend --extra lidar python -B -m scripts.verify
```

Integration tests that require sensor data or external detector files skip when those inputs are absent. Raw scans, camera images, local annotations and trained research checkpoints stay outside Git.
