# Evaluation guide

## Paired Studio replay

Run the replay against a fresh database. The [runner](../scripts/benchmark_studio_qc.py) works on temporary SQLite copies. Each arm gets the same inputs and timestamps. The selected sample includes eight objects and nine intervals because the occlusion case has two independent spans.

```sh
python3 scripts/start_demo.py --prepare-only --demo artifacts/evaluation
uv run --project backend --extra lidar python -B -m scripts.benchmark_studio_qc artifacts/evaluation artifacts/paired.csv
git diff --no-index docs/STUDIO_QC.csv artifacts/paired.csv
```

The last command produces no diff for an exact replay. With a nondefault dataset path, add `--data PATH` to the first command.

| Task | Pairs | Baseline → assisted method | Mean center error (cm) | Mean 3D IoU | Both checks passed |
|---|---:|---|---:|---:|---:|
| Interpolation | 51 | Auto → refine using each intermediate scan | 139.43 → 2.10 | 0.426 → 0.957 | 0 → 51 |
| One-step forecast | 9 | Bounded constant velocity → history-based predictor | 31.70 → 25.51 | 0.554 → 0.598 | 0 → 1 |
| One-step tracking | 9 | Bounded constant velocity → fit with a new scan | 31.70 → 0.82 | 0.554 → 0.965 | 0 → 9 |

[Paired frames](STUDIO_QC.csv) · [Derived summary](../dashboard-data/studio-replay.json) · [Case roster](DEMO.md)

The interpolation arm uses 51 of 53 intermediate positions. F23 and F24 in case 04 have no valid reference. The forecast uses two consecutive past anchors per span. Case 04 starts at F25 and F26 to make F27 scorable. The tracking arm reads the target scan. Never report its accuracy as forecast accuracy.

### Acceptance

- Geometry requires 3D center error ≤ 0.30 m, absolute yaw error ≤ 5° and 3D intersection over union ≥ 0.70 for vehicles in the demo or ≥ 0.50 for the pedestrian.
- Point support requires a nonempty intersection containing at least 90% of each box’s point set. The extreme shared points must come within 10 cm of each predicted face in box coordinates.
- The joint score requires both checks. For example, the baseline met geometry on four intermediate frames but met both checks on zero. A count of zero does not mean the method produced zero boxes.
- Missing references stay outside frame-level denominators. A missing prediction at an evaluable position fails. A full pass requires every intermediate position to have a reference and a passing prediction.

## Broader retrospective comparison

The dashboard’s research table compares **two assisted algorithms**. Both pass 51/51 scorable interpolation frames on the reviewed subset. The replay above uses an unassisted baseline, so it answers a different question.

The broader roster contains 8 reviewed objects and two additional cohorts of 52 and 123. Of 183 indexed objects, 182 were evaluated. On standard interpolation, V6 passed 429 and V7 passed 460 of 1,117 evaluable positions out of 1,131. Forty-two boxes improved and eleven regressed. Both methods passed 15 of 163 full segments.

On 71 long segments, 1,035 of 1,065 intermediate positions were scorable. Across 16-step intervals, the automatic V7 method passed 357 boxes. After offline reference-assisted review, 426 boxes passed. Only one full segment passed at either stage. These outcomes do not measure improvements in annotation time or performance on unseen driving logs.

## Rebuild dashboard data

```sh
python3 -m scripts.build_dashboard_data --check
python3 -m scripts.check_v8_v11
```

Omit `--check` from the first command to regenerate the JSON. The script combines [paired research rows](../research/guide_v7/paired.csv), cohort indexes, risk flags, audited positions, QC labels and [Studio outputs](STUDIO_QC.csv). For ground risk, use the number of pairs with an available ground estimate. Neighbor overlap is a warning that requires an identity check.
