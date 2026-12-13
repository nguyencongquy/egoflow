# EgoFlow backend

The Python service handles scene ingestion, keyframe editing, track propagation, quality review and export. SQLite stores scene state, tracks, revisions and events. The [pipeline reference](../docs/PIPELINE.md) lists the API and data contract.

From the repository root, start a local sample API for frontend development.

```sh
uv sync --project backend --extra lidar --frozen
uv run --project backend --extra lidar python -m n1_02b serve --sample --api-only --host 127.0.0.1 --port 8080 --db artifacts/dev.sqlite3
```

Use [the demo launcher](../README.md#run-the-demo) for recorded sensor data.

| Entry point | Responsibility |
|---|---|
| [Service](n1_02b/service.py) | Revision checks, workflow, edits, undo and export |
| [Transforms](n1_02b/contract.py) | Coordinate systems, orientation and box types |
| [LiDAR adapter](n1_02b/lidar_assist.py) | Method availability and scene policy |
| [Runtime](egoflow_lidar/runtime.py) | Scan fitting, tracking and interpolation |
| [Comparison](n1_02b/research_compare.py) | Offline evaluation of candidate algorithms |

The optional `lidar` extra installs NumPy and SciPy. Keep sensor data and local databases out of Git. For regression checks, run the [verification commands](../README.md#development).
