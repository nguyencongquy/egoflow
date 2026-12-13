# Research evidence

The English application includes the inputs used to validate the dashboard and replay reviewed labels. [Team G05’s original research tree](https://github.com/nguyencongquy/egoflow/tree/g05-baseline/research) holds the full experiments, historical interfaces and Vietnamese reports. That tag preserves the source version associated with each result.

| Evidence | Purpose |
|---|---|
| [Labels](yaw_qc/labels.json) and [roster](yaw_qc/roster.json) | Identify the eight selected objects and their reviewed boxes |
| [Paired benchmark](guide_v7/paired.csv) | Compare two assisted configurations frame by frame |
| [Long-interval audit](Audit_before_V12/stages.csv) | Trace all 1,065 positions through the reviewed stages |
| [Algorithm comparisons](v8_v11_metrics.json) | Separate automatic candidate selection and reference-assisted review |
| [Proposed architecture](https://github.com/nguyencongquy/egoflow/blob/g05-baseline/docs/ARCHITECTURE_V8_V11_VI.md) | Original design for keeping candidate review separate from inference |

The numbered experiment folders on this branch contain verification inputs, including files covered by the original SHA-256 manifests. For the complete experiment source, use the tag above. The work originated in [G05’s N1-02B project](https://github.com/phonghoang30082004/G05-T039-N1-02B-Propagate-cuboid-3D-qua-frame-bang-ego-pose).

## Replay the historical audit

For offline checks with no sensor files, run `python3 -m scripts.check_v8_v11` from the repository root. To reconstruct the original research report on macOS or Linux, use a full clone with the `g05-baseline` tag, Python 3.11–3.13 and nuScenes mini.

```sh
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install -r research/requirements.txt
make audit PYTHON=python
```

The target extracts the tagged backend and research files into a fresh folder under `artifacts/`. It replays the original audit in that directory and prints the location. The default dataset path is `data/nuscenes-mini`. Set `NUSCENES_ROOT` to use a different absolute path. This replay uses archived outputs and does not retrain all models.

For the English application and current paired benchmark, see [the demo](../docs/DEMO.md) and [evaluation guide](../docs/BENCHMARK_METHODOLOGY.md).
