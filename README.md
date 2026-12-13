# EgoFlow — 3D LiDAR annotation

**Nguyen Cong Quy · Private English edition**

EgoFlow follows a selected object through LiDAR scans. An annotator places 3D boxes at keyframes. The software compensates for the sensor vehicle’s motion, estimates boxes in between, and suggests where to check the track. Six synchronized camera views help the annotator confirm identity and occlusion.

![EgoFlow home page with a 3D sensor vehicle](docs/home.png)

[Run the demo](#run-the-demo) · [Eight cases](docs/DEMO.md) · [Benchmark](docs/BENCHMARK_METHODOLOGY.md) · [Architecture](docs/PIPELINE.md) · [Research archive](research/README.md)

## My contribution

I integrated scan-assisted fitting and two-anchor interpolation into Studio, connected short-horizon prediction to the annotation workflow, and built paired evaluations for the dashboard. This edition adds English application text and a task-specific comparison derived from the Studio replay.

| Work | Source |
|---|---|
| LiDAR integration, forecasting and paired replay | [Studio integration](https://github.com/nguyencongquy/egoflow/commit/3623d52e748f1e752d9bdae41ed96c59f84230a2) |
| Frame-level dashboard data | [Metrics export](https://github.com/nguyencongquy/egoflow/commit/f5929e2e1fe2667aab240251f87aff17b9dc2e6a) |
| Candidate generation, temporal evidence and regression checks | [Research handoff](https://github.com/nguyencongquy/egoflow/commit/565480131376bd69cb03b7169bb75d2684fdd099) |
| Proposed separation of automatic tracking from review | [Architecture](https://github.com/nguyencongquy/egoflow/commit/2eb369262044f63aac517e5a98b9fca437d419d7) |

The original N1-02B project was developed by Team G05. The full history and [original snapshot](https://github.com/nguyencongquy/egoflow/tree/g05-baseline) preserve contributors’ work. This is a private portfolio edition. See [credits](docs/attribution.md) for third-party assets and data.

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
