# Studio demo

Choose **Research demo → QC** to open a scene with its first reviewed anchor. **Evaluate algorithms** uses separate benchmark inputs. **Annotate** opens empty scenes. The project [launcher](../README.md#run-the-demo) keeps each local database separate.

## Reviewed cases

| ID | Object | Scene | Evaluation anchors | Scored frames | What to inspect |
|---|---|---|---|---:|---|
| 01 | Truck | 0916 | F12–19 | 6 | Stationary target while the sensor vehicle moves |
| 02 | NUS bus | 0916 | F20–23 | 2 | Front and rear boundaries, yaw and ground clearance |
| 03 | Turning SUV | 0103 | F10–19 | 8 | Center and heading through the turn |
| 04 | Speed change | 0553 | F21–29 | 5 | F23 and F24 have no valid reference |
| 05 | Occlusion | 0916 | F0–2 and F8–13 | 5 | Outside at F4–5. Keep the two spans separate |
| 06 | Pedestrian | 1094 | F14–16 | 1 | Sparse returns and changes in stance |
| 07 | Sedan | 0103 | F19–29 | 9 | For prediction, use F19 and F20 to forecast F21 |
| 08 | Toyota | 0757 | F13–29 | 15 | Inspect all intermediate scans on a long interval |

## Walkthrough

1. Open the bus at F20. Check the visible returns in top, side and end views. Use camera images to confirm the same bus across frames. Only LiDAR supports the 3D fit.
2. Inspect the next proposed anchor or move to F23. Keep the same track ID. Fit a draft against the points and confirm with **K** only after checking center, orientation and bottom height.
3. Check F21 and F22. Reject boxes that include road surface or another vehicle, or extend beyond supported boundaries. A point count alone does not establish a valid fit. Leave a box unconfirmed when returns are insufficient.
4. Open the sedan at F19. Confirm a second anchor at F20 and compare the F21 forecast against the later scan-assisted draft. Only the forecast is available before the F21 scan arrives.
5. On the dashboard, select interpolation, forecast or tracking. The replay summary compares assistance off and on. The frame table compares two research configurations. [Scoring details](BENCHMARK_METHODOLOGY.md).

For this demo, mark partial obstruction as **Occluded**. Mark confirmed complete disappearance across sensors as **Outside** and check the track ID on reappearance. Sparse points alone do not imply absence. A camera view cannot determine 3D box geometry on its own.

## Original reference cases

**Legacy** keeps the nuScenes anchor set for historical comparison. The eight intervals cover ego motion, sparse returns, turning, speed change, occlusion, pedestrian motion, forecasting and manual correction. Their IDs are local to that set.

In **Evaluate algorithms**, open Legacy 03 or 04 with reference inputs. Compare the two original anchors against Dynamic Multi-Anchor with two outer frames. Case 03 adds F7 and F24 around F8–23. Case 04 adds F3 and F21 around F4–20. The scored interval stays fixed. Switching to workspace anchors disables outer reference inputs.
