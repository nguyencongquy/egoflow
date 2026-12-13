"""Two-anchor production interpolation. Accelerated yaw-only score stays in a separate arm."""
import math
from functools import lru_cache

from n1_02b.contract import yaw_from_quat
from n1_02b.independent_scorer import score_box_pair
from n1_02b.motion_adapters import predict_segment_boxes_with_diagnostics
from io_data import anchor, query, ref_row

def min_iou(cat):
    return .5 if cat.startswith(("human.pedestrian","vehicle.bicycle","vehicle.motorcycle","pedestrian","bicycle")) else .7

def strict(score, category):
    return score.xyz_err_m <= .3 and score.yaw_err_deg <= 5 and score.iou_3d >= min_iou(category)

def predict(scene, handle, category, left, right, left_box, right_box, mode="auto", outer=(None,None)):
    l=anchor(scene,handle,left,left_box)
    r=anchor(scene,handle,right,right_box)
    return predict_segment_boxes_with_diagnostics(l,r,[query(scene,handle,k) for k in range(left+1,right)],curve_mode=mode,
                 category_name=category,left_adjacent=outer[0],right_adjacent=outer[1])

@lru_cache(maxsize=30000)
def _score(geometry_p,geometry_gt):
    return score_box_pair(ref_row(geometry_p),ref_row(geometry_gt))

def measure(box, reference, category):
    score=_score((tuple(box.center_xyz),tuple(box.size_wlh),tuple(box.rotation_wxyz)),
                 tuple(map(tuple,reference)))
    return dict(strict=strict(score,category),hq=score.iou_3d>=.95,
        iou=score.iou_3d,bev=score.bev_iou,xyz=score.xyz_err_m,xy=score.xy_err_m,
        yaw=score.yaw_err_deg,method=box.method_used,fallback=box.fallback_reason)

def is_vehicle(cat):
    return cat.startswith(("vehicle.car","vehicle.bus","vehicle.truck","vehicle.trailer","vehicle.construction",
                           "human.pedestrian","vehicle.bicycle","vehicle.motorcycle"))
