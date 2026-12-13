"""Optional sensor-only Studio engines, ported from research/guide_v7."""

import os
from importlib.util import find_spec


def enabled(scene):
    if not scene.dataroot or scene.scene_token.startswith("sample-scene-"):
        return False
    mode = os.getenv("N1_LIDAR_ASSIST", "demo")
    if mode != "1" and not (
        mode == "demo" and scene.batch_id in ("research-guide", "research-clean")
    ):
        return False
    return available()


def available():
    return (
        os.getenv("N1_LIDAR_ASSIST") != "0"
        and find_spec("egoflow_lidar") is not None
        and find_spec("numpy") is not None
        and find_spec("scipy") is not None
    )
