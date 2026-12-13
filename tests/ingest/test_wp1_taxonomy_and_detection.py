"""WP1 unit and integration tests for all-23 taxonomy, nuScenes ingest, Khoa replay parity, and LiDAR proposals."""

from __future__ import annotations

import ast
import gzip
import json
import math
from pathlib import Path
import tempfile
import unittest

from tests import REPO_ROOT
from n1_02b.contract import PoseTransform, box_global_to_lidar, quat_from_yaw
from n1_02b.detection_ingest import (
    KHOA_CHECKPOINT_SHA256,
    KHOA_MODEL_ID,
    generate_class_agnostic_lidar_proposals,
    load_and_audit_detections,
    verify_khoa_car_replay_parity,
)
from n1_02b.nuscenes_mini import (
    NuScenesMiniDataset,
    inventory_dataroot_sensors,
    load_scene_sensor_records,
)
from n1_02b.taxonomy import (
    ALL_NATIVE_CATEGORIES,
    CATEGORY_FAMILIES,
    CLASS_AGNOSTIC_CATEGORY,
    CLASSES,
    COARSE_DETECTOR_CATEGORIES,
    NATIVE_CATEGORY_SPECS,
    are_categories_compatible,
    build_class_support_matrix,
    get_class_spec,
    get_native_class_spec,
    normalize_class_name,
    resolve_category,
    taxonomy_payload,
)
from tests.fixtures.shared_contract_fixture import (
    ALL_23_NUSCENES_CATEGORIES,
    build_acceptance_16f_fixture,
)

REAL_MINI_ROOT = Path("data/nuscenes-mini")
REAL_TRAINVAL_ROOT = Path("data/nuscenes-trainval")
KHOA_DET_DIR = Path(
    "artifacts/imports/n1_02b_production_ml_architecture_upgrade/results/ml_prelabel/detections"
)


class TestWP1TaxonomyAndDetection(unittest.TestCase):
    def test_all_23_native_categories_and_backward_compat(self) -> None:
        self.assertEqual(len(CLASSES), 8)
        self.assertEqual(len(NATIVE_CATEGORY_SPECS), 23)
        self.assertEqual(ALL_NATIVE_CATEGORIES, tuple(sorted(ALL_23_NUSCENES_CATEGORIES)))
        self.assertEqual(len(COARSE_DETECTOR_CATEGORIES), 10)
        self.assertEqual(CLASS_AGNOSTIC_CATEGORY, "proposal.class_agnostic")

        for cat in ALL_23_NUSCENES_CATEGORIES:
            self.assertIn(cat, NATIVE_CATEGORY_SPECS)
            spec = NATIVE_CATEGORY_SPECS[cat]
            self.assertEqual(spec.nuscenes_category, cat)
            self.assertEqual(len(spec.default_size_wlh), 3)
            self.assertTrue(all(v > 0.0 for v in spec.default_size_wlh))
            self.assertIn(spec.family, CATEGORY_FAMILIES)
            self.assertGreater(spec.max_speed_mps, 0.0)

            rec = resolve_category(cat)
            self.assertEqual(rec.native_category, cat)
            self.assertEqual(rec.granularity, "fine_confirmed")
            self.assertFalse(rec.needs_categorization)

        # Legacy helpers remain backward-compatible
        self.assertEqual(normalize_class_name("car"), "car")
        self.assertEqual(get_class_spec("car").nuscenes_category, "vehicle.car")
        payload = taxonomy_payload()
        self.assertEqual(len(payload["classes"]), 8)
        self.assertEqual(len(payload["native_categories"]), 23)
        self.assertEqual(len(payload["coarse_detector_classes"]), 10)
        self.assertEqual(len(payload["support_matrix"]), 24)  # 23 native + custom.*

    def test_coarse_parent_non_invention_and_unknown_future_category(self) -> None:
        # Hard rule: never invent fine subtypes for ambiguous parent labels
        ped = resolve_category("pedestrian")
        self.assertEqual(ped.native_category, "pedestrian")
        self.assertNotEqual(ped.native_category, "human.pedestrian.adult")
        self.assertEqual(ped.project_class, "pedestrian")
        self.assertEqual(ped.granularity, "detector_coarse")
        self.assertFalse(ped.needs_categorization)
        self.assertEqual(ped.parent_coarse_label, "pedestrian")

        bus = resolve_category("bus")
        self.assertEqual(bus.native_category, "bus")
        self.assertNotEqual(bus.native_category, "vehicle.bus.rigid")
        self.assertEqual(bus.project_class, "bus")
        self.assertEqual(bus.granularity, "detector_coarse")
        self.assertFalse(bus.needs_categorization)
        self.assertEqual(bus.parent_coarse_label, "bus")

        # Even with confirmed_fine=True, ambiguous parent labels must not invent subtypes
        self.assertEqual(resolve_category("pedestrian", confirmed_fine=True).native_category, "pedestrian")
        self.assertEqual(resolve_category("bus", confirmed_fine=True).native_category, "bus")

        # Class-agnostic proposals require categorization
        for alias in ("proposal.class_agnostic", "unknown_object"):
            ca = resolve_category(alias)
            self.assertEqual(ca.native_category, "proposal.class_agnostic")
            self.assertEqual(ca.granularity, "class_agnostic")
            self.assertTrue(ca.needs_categorization)

        # Arbitrary future unknown category preserved losslessly
        custom = resolve_category("custom.autonomous_delivery_bot")
        self.assertEqual(custom.native_category, "custom.autonomous_delivery_bot")
        self.assertEqual(custom.project_class, "custom")
        self.assertEqual(custom.granularity, "custom_unknown")
        self.assertFalse(custom.needs_categorization)

        # Safe fallback spec never crashes
        for probe in ("animal", "pedestrian", "bus", "proposal.class_agnostic", "custom.future_bot_v9", ""):
            spec = get_native_class_spec(probe)
            self.assertTrue(all(v > 0.0 for v in spec.default_size_wlh))

        # Category compatibility checks
        self.assertTrue(are_categories_compatible("pedestrian", "human.pedestrian.child"))
        self.assertTrue(are_categories_compatible("bus", "vehicle.bus.bendy"))
        self.assertTrue(are_categories_compatible("proposal.class_agnostic", "animal"))
        self.assertFalse(are_categories_compatible("vehicle.car", "human.pedestrian.adult"))
        self.assertFalse(are_categories_compatible("vehicle.truck", "movable_object.trafficcone"))

    def test_nuscenes_loader_preserve_native_categories_and_sensor_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fx = build_acceptance_16f_fixture(root)
            tdir = root / fx["version"]

            # Add synthetic category, instance, and annotation tables with rare & unknown categories
            cats = [
                {"token": "c_car", "name": "vehicle.car"},
                {"token": "c_animal", "name": "animal"},
                {"token": "c_rack", "name": "static_object.bicycle_rack"},
                {"token": "c_child", "name": "human.pedestrian.child"},
                {"token": "c_custom", "name": "custom.autonomous_delivery_bot"},
            ]
            insts = [{"token": f"i_{i}", "category_token": c["token"]} for i, c in enumerate(cats)]
            sample0 = json.loads((tdir / "sample.json").read_text())[0]["token"]
            anns = [
                {
                    "token": f"a_{i}",
                    "sample_token": sample0,
                    "instance_token": f"i_{i}",
                    "translation": [10.0 + i * 3.0, 2.0, 0.8],
                    "size": [1.2, 2.0, 1.4],
                    "rotation": [1.0, 0.0, 0.0, 0.0],
                    "num_lidar_pts": 25,
                }
                for i in range(len(cats))
            ]
            (tdir / "category.json").write_text(json.dumps(cats), encoding="utf-8")
            (tdir / "instance.json").write_text(json.dumps(insts), encoding="utf-8")
            (tdir / "sample_annotation.json").write_text(json.dumps(anns), encoding="utf-8")

            # Default loader still returns ONLY vehicle.car
            ds_default = NuScenesMiniDataset(root, version=fx["version"])
            self.assertEqual(
                {b.category_name for b in ds_default.ground_truth_store().all_boxes()},
                {"vehicle.car"},
            )

            # Native mode returns ALL categories verbatim including animal, bicycle_rack, custom
            ds_native = NuScenesMiniDataset(
                root,
                version=fx["version"],
                category_name=None,
                preserve_native_categories=True,
            )
            loaded_cats = {b.category_name for b in ds_native.ground_truth_store().all_boxes()}
            self.assertEqual(
                loaded_cats,
                {
                    "vehicle.car",
                    "animal",
                    "static_object.bicycle_rack",
                    "human.pedestrian.child",
                    "custom.autonomous_delivery_bot",
                },
            )

            # Explicit category_names subset
            ds_sub = NuScenesMiniDataset(
                root,
                version=fx["version"],
                category_name=None,
                preserve_native_categories=True,
                category_names=["animal", "static_object.bicycle_rack"],
            )
            self.assertEqual(
                {b.category_name for b in ds_sub.ground_truth_store().all_boxes()},
                {"animal", "static_object.bicycle_rack"},
            )

            # Delete GT files and confirm inventory_dataroot_sensors runs purely on sensor tables
            (tdir / "sample_annotation.json").unlink()
            (tdir / "instance.json").unlink()
            inv = inventory_dataroot_sensors(root, version=fx["version"])
            self.assertEqual(inv["lidar_keyframes_expected"], fx["frame_count"])
            self.assertEqual(inv["lidar_keyframes_on_disk"], fx["frame_count"])
            self.assertTrue(inv["has_all_lidar_keyframes"])
            self.assertEqual(inv["missing_lidar_keyframe_count"], 0)

    def test_detection_ingest_audits_transforms_dedup_missing_and_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fx = build_acceptance_16f_fixture(root)
            recs = load_scene_sensor_records(fx["dataroot"], version=fx["version"])
            frames = recs[0]["frames"]
            f0 = frames[0]
            f1 = frames[1]
            # Deliberately omit frames[2:] to verify missing-frame audit

            # Build a lidar-frame detection and verify exact lidar -> global transform
            calib = PoseTransform(
                tuple(f0["lidar_calib"]["translation"]),
                tuple(f0["lidar_calib"]["rotation"]),
            )
            ego0 = PoseTransform(
                tuple(f0["lidar_ego_pose"]["translation"]),
                tuple(f0["lidar_ego_pose"]["rotation"]),
            )
            expected_global_c = (20.0, 3.0, 0.86)
            expected_global_q = quat_from_yaw(0.35)
            lidar_c, lidar_q = box_global_to_lidar(expected_global_c, expected_global_q, calib, ego0)

            # Test nuScenes results-wrapped JSON in lidar frame with:
            # - valid car (unnormalized quat)
            # - overlapping duplicate car (should be suppressed)
            # - coarse pedestrian & bus (must stay detector_coarse!)
            # - invalid non-positive size box (rejected)
            # - timestamp mismatch box (rejected)
            # - below min_score box (filtered)
            results_payload = {
                "meta": {"use_lidar": True, "use_camera": False},
                "results": {
                    f0["sample_token"]: [
                        {
                            "sample_token": f0["sample_token"],
                            "timestamp_us": f0["timestamp_us"],
                            "translation": list(lidar_c),
                            "size": [1.92, 4.62, 1.72],
                            "rotation": [v * 2.0 for v in lidar_q],  # unnormalized -> norm=2.0
                            "detection_name": "car",
                            "detection_score": 0.91,
                        },
                        {
                            "sample_token": f0["sample_token"],
                            "translation": [lidar_c[0] + 0.05, lidar_c[1], lidar_c[2]],
                            "size": [1.92, 4.62, 1.72],
                            "rotation": list(lidar_q),
                            "detection_name": "car",
                            "detection_score": 0.62,  # duplicate of 0.91 car
                        },
                        {
                            "sample_token": f0["sample_token"],
                            "translation": [12.0, -4.0, -0.9],
                            "size": [0.68, 0.72, 1.76],
                            "rotation": [1.0, 0.0, 0.0, 0.0],
                            "detection_name": "pedestrian",
                            "detection_score": 0.77,
                        },
                        {
                            "sample_token": f0["sample_token"],
                            "translation": [22.0, -8.0, 0.2],
                            "size": [2.90, 11.2, 3.35],
                            "rotation": [1.0, 0.0, 0.0, 0.0],
                            "detection_name": "bus",
                            "detection_score": 0.83,
                        },
                        {
                            "sample_token": f0["sample_token"],
                            "translation": [5.0, 1.0, 0.0],
                            "size": [-1.0, 4.0, 1.5],  # invalid negative size
                            "rotation": [1.0, 0.0, 0.0, 0.0],
                            "detection_name": "car",
                            "detection_score": 0.80,
                        },
                        {
                            "sample_token": f0["sample_token"],
                            "timestamp_us": f0["timestamp_us"] + 999,  # mismatch
                            "translation": [8.0, 1.0, 0.0],
                            "size": [1.9, 4.5, 1.7],
                            "rotation": [1.0, 0.0, 0.0, 0.0],
                            "detection_name": "car",
                            "detection_score": 0.80,
                        },
                        {
                            "sample_token": f0["sample_token"],
                            "translation": [15.0, 5.0, 0.0],
                            "size": [1.9, 4.5, 1.7],
                            "rotation": [1.0, 0.0, 0.0, 0.0],
                            "detection_name": "car",
                            "detection_score": 0.02,  # below min_score=0.05
                        },
                    ],
                    f1["sample_token"]: [],
                },
            }
            det_path = root / "results_nusc.json.gz"
            with gzip.open(det_path, "wt", encoding="utf-8") as fh:
                json.dump(results_payload, fh)

            res1 = load_and_audit_detections(
                det_path,
                recs,
                model_id="test_cp_v1",
                checkpoint_sha256="abc123",
                min_score=0.05,
                source_frame="lidar",
                deduplicate=True,
            )
            res2 = load_and_audit_detections(
                det_path,
                recs,
                model_id="test_cp_v1",
                checkpoint_sha256="abc123",
                min_score=0.05,
                source_frame="lidar",
                deduplicate=True,
            )
            self.assertEqual(res1["prediction_version_id"], res2["prediction_version_id"])

            audit = res1["audit"]
            self.assertEqual(audit["total_kept_detections"], 3)  # 1 car + 1 ped + 1 bus
            self.assertEqual(audit["duplicate_suppressed_count"], 1)
            self.assertEqual(audit["invalid_size_count"], 1)
            self.assertEqual(audit["timestamp_mismatches"], 1)
            self.assertEqual(audit["filtered_below_min_score"], 1)
            self.assertEqual(audit["quaternions_renormalized_count"], 1)
            self.assertGreater(audit["max_quat_norm_drift"], 0.99)
            self.assertLess(audit["max_transform_roundtrip_err_m"], 1e-9)
            self.assertEqual(audit["missing_frame_count"], len(frames) - 2)
            self.assertEqual(audit["empty_detection_frame_count"], 1)
            self.assertFalse(audit["passed"])  # because invalid_size + timestamp_mismatch occurred

            # Verify lidar -> global transform precision on the kept car box
            car_box = next(b for b in res1["boxes"] if b.category.native_category == "vehicle.car")
            for got, exp in zip(car_box.center_xyz, expected_global_c):
                self.assertAlmostEqual(got, exp, places=9)

            # Verify coarse parent labels preserved (never invented fine subtypes!)
            ped_box = next(b for b in res1["boxes"] if b.category.native_category == "pedestrian")
            bus_box = next(b for b in res1["boxes"] if b.category.native_category == "bus")
            self.assertEqual(ped_box.category.granularity, "detector_coarse")
            self.assertEqual(bus_box.category.granularity, "detector_coarse")

    def test_class_agnostic_lidar_proposals_synthetic_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = build_acceptance_16f_fixture(tmp)
            recs = load_scene_sensor_records(fx["dataroot"], version=fx["version"])
            fr7 = dict(recs[0]["frames"][7])
            fr7["scene_token"] = recs[0]["scene_token"]

            f7_boxes = [b for b in fx["canonical_boxes"] if b.frame_index == 7]
            bike_gt = next(b for b in f7_boxes if b.track_id == "bike-mid-001")
            without_bike = [b for b in f7_boxes if b.track_id != "bike-mid-001"]

            res = generate_class_agnostic_lidar_proposals(
                fr7,
                Path(fx["dataroot"]) / fr7["lidar_filename"],
                existing_boxes=without_bike,
            )
            self.assertGreater(res["points_processed"], 400)
            self.assertGreaterEqual(res["duplicate_suppressed_count"], 3)
            self.assertEqual(len(res["proposals"]), 1)

            prop = res["proposals"][0]
            self.assertEqual(prop.category.native_category, "proposal.class_agnostic")
            self.assertEqual(prop.category.granularity, "class_agnostic")
            self.assertTrue(prop.category.needs_categorization)
            self.assertEqual(prop.provenance.source_kind, "lidar_proposal")
            self.assertEqual(prop.provenance.review_state, "needs_categorization")

            dxy = math.hypot(
                prop.center_xyz[0] - bike_gt.center_xyz[0],
                prop.center_xyz[1] - bike_gt.center_xyz[1],
            )
            self.assertLess(dxy, 0.35)

    def test_real_nuscenes_and_khoa_car_replay_parity(self) -> None:
        if not REAL_MINI_ROOT.is_dir() or not KHOA_DET_DIR.is_dir():
            self.skipTest("Local real nuScenes-mini or Khoa detections not present")

        # 1. Sensor inventory on real mini (and trainval if present)
        inv_mini = inventory_dataroot_sensors(REAL_MINI_ROOT, version="v1.0-mini")
        self.assertEqual(inv_mini["lidar_keyframes_expected"], 404)
        self.assertEqual(inv_mini["lidar_keyframes_on_disk"], 404)
        self.assertEqual(inv_mini["lidar_sweeps_on_disk"], 0)
        self.assertTrue(inv_mini["has_all_lidar_keyframes"])

        # 2. All-23 native GT load on real mini
        ds_native = NuScenesMiniDataset(
            REAL_MINI_ROOT,
            version="v1.0-mini",
            category_name=None,
            preserve_native_categories=True,
        )
        all_gt = ds_native.ground_truth_store().all_boxes()
        self.assertEqual(len(all_gt), 18538)
        self.assertEqual(len(ds_native.declared_categories), 23)
        self.assertIn("static_object.bicycle_rack", {b.category_name for b in all_gt})

        # 3. Khoa car replay parity check
        parity = verify_khoa_car_replay_parity(KHOA_DET_DIR, REAL_MINI_ROOT)
        self.assertTrue(parity["passed"])
        self.assertEqual(parity["model_id"], KHOA_MODEL_ID)
        self.assertEqual(parity["checkpoint_sha256"], KHOA_CHECKPOINT_SHA256)
        self.assertEqual(parity["splits"]["mini_val"]["sample_count"], 81)
        self.assertEqual(parity["splits"]["mini_val"]["car_box_count"], 3370)
        self.assertTrue(parity["splits"]["mini_val"]["sha256_match"])
        self.assertEqual(parity["splits"]["mini_train"]["sample_count"], 323)
        self.assertEqual(parity["splits"]["mini_train"]["car_box_count"], 6298)
        self.assertTrue(parity["splits"]["mini_train"]["sha256_match"])
        self.assertFalse(parity["unfiltered_results_present_locally"])

        # 4. Real .pcd.bin class-agnostic proposals with diagnostics
        sc = ds_native.scene("scene-0103")
        fr0 = sc.frames[0]
        dets = load_and_audit_detections(
            KHOA_DET_DIR / "mini_val_car_dets.json.gz",
            [sc],
            model_id=KHOA_MODEL_ID,
            checkpoint_sha256=KHOA_CHECKPOINT_SHA256,
        )
        prop_res = generate_class_agnostic_lidar_proposals(
            fr0,
            REAL_MINI_ROOT / fr0.lidar_filename,
            existing_boxes=dets["boxes_by_sample"].get(fr0.sample_token, []),
        )
        self.assertGreater(prop_res["points_processed"], 10000)
        self.assertGreater(prop_res["point_sparsity_count"], 0)
        self.assertGreater(prop_res["merged_cluster_candidates"], 0)
        self.assertGreater(prop_res["duplicate_suppressed_count"], 0)
        self.assertGreater(len(prop_res["proposals"]), 0)
        self.assertTrue(all(p.category.needs_categorization for p in prop_res["proposals"]))

        # 5. Class support matrix with real mini & trainval
        if REAL_TRAINVAL_ROOT.is_dir():
            matrix = build_class_support_matrix(REAL_MINI_ROOT, REAL_TRAINVAL_ROOT)
            self.assertEqual(len(matrix), 24)
            by_cat = {r["native_category"]: r for r in matrix}
            self.assertEqual(by_cat["vehicle.car"]["mini_train_boxes"], 5051)
            self.assertEqual(by_cat["vehicle.car"]["mini_val_boxes"], 2568)
            self.assertEqual(by_cat["vehicle.car"]["trainval_boxes"], 493322)
            self.assertEqual(by_cat["vehicle.car"]["local_khoa_detector"], "supported")
            self.assertEqual(by_cat["human.pedestrian.adult"]["centerpoint_10class_capability"], "coarse")
            self.assertEqual(by_cat["static_object.bicycle_rack"]["centerpoint_10class_capability"], "manual_only")
            for zero_cat in (
                "animal",
                "human.pedestrian.stroller",
                "human.pedestrian.wheelchair",
                "vehicle.emergency.ambulance",
                "vehicle.emergency.police",
            ):
                self.assertEqual(by_cat[zero_cat]["mini_total_boxes"], 0)
                self.assertEqual(by_cat[zero_cat]["centerpoint_10class_capability"], "no_evidence")
                self.assertEqual(by_cat[zero_cat]["trainval_lidar_keyframes_on_disk"], 0)

    def test_pure_stdlib_and_zero_gt_leakage_ast(self) -> None:
        forbidden_imports = {"numpy", "scipy", "sklearn", "torch", "mmdet3d"}
        forbidden_gt_tokens = (
            "sample_annotation.json",
            "instance.json",
            "ground_truth_store",
            "GroundTruthStore",
        )
        for rel in ("backend/n1_02b/taxonomy.py", "backend/n1_02b/detection_ingest.py"):
            src = (REPO_ROOT / rel).read_text(encoding="utf-8")
            tree = ast.parse(src, filename=rel)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotIn(alias.name.split(".")[0], forbidden_imports)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertNotIn(node.module.split(".")[0], forbidden_imports)
            for tok in forbidden_gt_tokens:
                self.assertNotIn(tok, src, f"Forbidden GT reference {tok!r} found in {rel}")

        # Also verify load_scene_sensor_records and inventory_dataroot_sensors never touch GT tables in code
        nusc_src = (REPO_ROOT / "backend/n1_02b/nuscenes_mini.py").read_text(encoding="utf-8")
        nusc_tree = ast.parse(nusc_src, filename="backend/n1_02b/nuscenes_mini.py")
        for node in nusc_tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in (
                "load_scene_sensor_records",
                "inventory_dataroot_sensors",
            ):
                stmts = node.body
                if (
                    stmts
                    and isinstance(stmts[0], ast.Expr)
                    and isinstance(stmts[0].value, ast.Constant)
                    and isinstance(stmts[0].value.value, str)
                ):
                    stmts = stmts[1:]
                for stmt in stmts:
                    for sub in ast.walk(stmt):
                        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                            for tok in forbidden_gt_tokens:
                                self.assertNotIn(tok, sub.value, f"GT literal {tok!r} in {node.name}")
                        elif isinstance(sub, ast.Name):
                            self.assertNotIn(sub.id, forbidden_gt_tokens)
                        elif isinstance(sub, ast.Attribute):
                            self.assertNotIn(sub.attr, forbidden_gt_tokens)

    def test_colab_allclass_package_and_manifest_integrity(self) -> None:
        colab_dir = REPO_ROOT / "colab"
        manifest_path = colab_dir / "scene_manifest_mini10.json"
        nb_path = colab_dir / "G05_AllClass_CenterPoint_Prelabel.ipynb"
        script_path = colab_dir / "run_allclass_centerpoint_colab.py"
        guide_path = colab_dir / "COLAB_INSTRUCTIONS.md"

        for p in (manifest_path, nb_path, script_path, guide_path):
            self.assertTrue(p.is_file(), f"Missing Colab artifact {p}")

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["total_scenes"], 10)
        self.assertEqual(manifest["total_samples"], 404)
        self.assertEqual(manifest["checkpoint_sha256"], KHOA_CHECKPOINT_SHA256)
        self.assertEqual(len(manifest["native_detector_classes"]), 10)
        val_car = sum(
            s["khoa_car_parity_expected_boxes"] for s in manifest["scenes"] if s["split"] == "mini_val"
        )
        train_car = sum(
            s["khoa_car_parity_expected_boxes"] for s in manifest["scenes"] if s["split"] == "mini_train"
        )
        self.assertEqual(val_car, 3370)
        self.assertEqual(train_car, 6298)

        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        self.assertEqual(nb["nbformat"], 4)
        self.assertGreaterEqual(len(nb["cells"]), 6)

        script_src = script_path.read_text(encoding="utf-8")
        ast.parse(script_src, filename=str(script_path))
        self.assertIn("torch==2.1.2", script_src)
        self.assertIn("mmcv==2.1.0", script_src)
        self.assertIn("mmdet==3.2.0", script_src)
        self.assertIn("mmdet3d==1.4.0", script_src)
        self.assertIn("nuscenes-devkit==1.1.11", script_src)
        self.assertIn("numpy==1.26.4", script_src)
        self.assertIn(KHOA_CHECKPOINT_SHA256, script_src)

        out_colab = Path("artifacts/outputs/G05-Studio-Production/colab")
        if out_colab.is_dir():
            for fname in (
                "scene_manifest_mini10.json",
                "G05_AllClass_CenterPoint_Prelabel.ipynb",
                "run_allclass_centerpoint_colab.py",
                "COLAB_INSTRUCTIONS.md",
            ):
                self.assertEqual(
                    (colab_dir / fname).read_bytes(),
                    (out_colab / fname).read_bytes(),
                    f"Mirror mismatch for {fname}",
                )


if __name__ == "__main__":
    unittest.main()
