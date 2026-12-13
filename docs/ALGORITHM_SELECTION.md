# Motion estimation and point support

Studio represents a box by its center, dimensions and orientation. It preserves the track ID when proposing a new box. An annotator still checks whether the selected points belong to that track.

## Coordinate transforms

Let `T(t)` map LiDAR points to global coordinates by composing sensor calibration with the ego pose at time `t`. For a stationary target, its center in a later LiDAR frame is `T(t)⁻¹ T(a) c(a)` in homogeneous coordinates. Global coordinates separate sensor motion from object motion.

For anchors at times `a` and `b`, use `u = (t − a) / (b − a)`. Linear interpolation in global coordinates gives `c(t) = (1 − u)c(a) + u c(b)`. Interpolate orientation along the short rotation. Auto can choose a cubic Hermite path when the heading evidence supports a turn. Transform the result back to the target LiDAR frame.

## Methods used in the demo

| Operation | Inputs and policy |
|---|---|
| Anchor fit | V7 estimates local ground and selects supported points. Review the candidate before accepting changes. |
| Auto interpolation | V7 refines intermediate boxes from each recorded scan. Inspect `attributes.lidar_assist` for `baseline_fallback` when scan support is insufficient. |
| Forecast | V6 uses past anchors and timestamps. The horizon cannot exceed the anchor gap, four frames or two seconds. |
| Tracking | V6 can update a draft after the next scan arrives. This operation has more information than forecasting. |
| Review suggestion | Recorded scans can identify a frame that needs attention. The annotator decides whether to add a keyframe. |

The [runtime](../backend/egoflow_lidar/runtime.py) and [Studio adapter](../backend/n1_02b/lidar_assist.py) isolate optional LiDAR assistance. The combined demo enables it with `N1_LIDAR_ASSIST=demo`. Inspect [evaluation results](BENCHMARK_METHODOLOGY.md) before changing defaults.

## Experiments and design

Later experiments studied motion hypotheses, candidate ranking, point clustering and multi-frame shape reconstruction. Automatic selection can improve aggregate scores while replacing previously correct boxes. The original proposal keeps the motion estimate separate from the fitted cuboid, records candidate provenance, and routes uncertain updates to review. The [research archive](../research/README.md) preserves the original proposal and experiments. Reference-assisted corrections remain outside automatic inference.
