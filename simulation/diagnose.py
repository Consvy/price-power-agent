"""效果异常诊断：按固定链路定位根因，不做无数据支撑的主观归因。

链路顺序（前一环断裂即停，避免跨模块错误归因）：
CSPU 数据异常 → 口碑（评分）下跌 → 转化效率下滑 → 档位降级 → 流量回落
"""

from __future__ import annotations

from typing import Any, Dict, List

from . import cspu as cspu_mod
from . import dataio, layering
from .config import DIAGNOSE


def _ratio_drop(prev: float, now: float) -> float:
    if not prev:
        return 0.0
    return max(0.0, (prev - now) / prev)


def _prev_tier(p: Dict[str, Any]) -> str:
    """用昨日指标反推上一版分层，用于识别档位降级。"""
    snapshot = dict(p)
    snapshot["rating"] = p["rating_prev"]
    snapshot["ctr_7d"] = p["ctr_prev_7d"]
    snapshot["cvr_7d"] = p["cvr_prev_7d"]
    return layering.quality_tier(layering.quality_score(snapshot))


def diagnose(item_id: str,
             products: List[Dict[str, Any]] | None = None,
             cspu_result: Dict[str, Any] | None = None) -> Dict[str, Any]:
    products = products if products is not None else dataio.load_products()
    cspu_result = cspu_result or cspu_mod.check(products)
    p = next((x for x in products if x["item_id"] == item_id), None)
    if p is None:
        raise KeyError("未找到商品 %s" % item_id)

    steps: List[Dict[str, Any]] = []
    verdict = "NORMAL"
    root = "无异常"

    # 1. 数据底座
    st, msg = cspu_mod.status_of(item_id, cspu_result)
    if st != "OK":
        steps.append({"link": "CSPU 数据", "status": "BROKEN", "evidence": msg})
        verdict, root = "DATA_ISSUE", "CSPU 聚合异常导致比价与流量判定失真"
        return _pack(p, steps, verdict, root)
    steps.append({"link": "CSPU 数据", "status": "OK", "evidence": "聚合关系正常"})

    # 2. 口碑
    rating_drop = round(p["rating_prev"] - p["rating"], 2)
    if rating_drop >= DIAGNOSE["rating_drop"]:
        steps.append({"link": "口碑", "status": "BROKEN",
                      "evidence": "评分 %.1f → %.1f（下跌 %.2f）" % (p["rating_prev"], p["rating"], rating_drop)})
        verdict, root = "PRODUCT_ISSUE", "评分下滑拖累转化，进而被档位降权"
        return _pack(p, steps, verdict, root)
    if p["rating"] < DIAGNOSE["rating_floor"]:
        steps.append({"link": "口碑", "status": "BROKEN",
                      "evidence": "评分 %.1f 低于 %.1f 红线" % (p["rating"], DIAGNOSE["rating_floor"])})
        verdict, root = "PRODUCT_ISSUE", "口碑长期不达标，商品不具备承接流量的基础"
        return _pack(p, steps, verdict, root)
    steps.append({"link": "口碑", "status": "OK", "evidence": "评分稳定在 %.1f" % p["rating"]})

    # 3. 转化效率
    cvr_drop = _ratio_drop(p["cvr_prev_7d"], p["cvr_7d"])
    ctr_drop = _ratio_drop(p["ctr_prev_7d"], p["ctr_7d"])
    if cvr_drop >= DIAGNOSE["cvr_drop_ratio"] or ctr_drop >= DIAGNOSE["ctr_drop_ratio"]:
        steps.append({"link": "转化效率", "status": "BROKEN",
                      "evidence": "CTR 跌幅 %.1f%%，CVR 跌幅 %.1f%%" % (ctr_drop * 100, cvr_drop * 100)})
        verdict, root = "PRODUCT_ISSUE", "CTR×CR 效率下滑，商品竞争力下降"
        return _pack(p, steps, verdict, root)
    steps.append({"link": "转化效率", "status": "OK",
                  "evidence": "CTR×CR 波动 %.1f%% / %.1f%%" % (ctr_drop * 100, cvr_drop * 100)})

    # 4. 档位
    tier_now, tier_prev = layering.quality_tier(layering.quality_score(p)), _prev_tier(p)
    if tier_now > tier_prev:          # Q 编号越大档位越低
        steps.append({"link": "档位", "status": "BROKEN",
                      "evidence": "档位由 %s 降至 %s" % (tier_prev, tier_now)})
        verdict, root = "STRATEGY_NORMAL", "档位降级带来的流量回落属策略正常调控"
        return _pack(p, steps, verdict, root)
    steps.append({"link": "档位", "status": "OK", "evidence": "档位维持 %s" % tier_now})

    # 5. 流量
    traffic_drop = _ratio_drop(p["impressions_prev_7d"], p["impressions_7d"])
    if traffic_drop >= DIAGNOSE["traffic_drop_ratio"]:
        crash = traffic_drop >= DIAGNOSE["traffic_crash_ratio"]
        steps.append({"link": "流量", "status": "BROKEN",
                      "evidence": "曝光跌幅 %.1f%%" % (traffic_drop * 100)})
        verdict = "INCIDENT" if crash else "STRATEGY_NORMAL"
        root = ("曝光腰斩且无前置指标异动，判定故障性下跌，需人工介入排查" if crash
                else "曝光回落但效率未降，判定为赛马机制下的正常波动")
        return _pack(p, steps, verdict, root)
    steps.append({"link": "流量", "status": "OK",
                  "evidence": "曝光波动 %.1f%%" % (traffic_drop * 100)})

    return _pack(p, steps, verdict, root)


def _pack(p: Dict[str, Any], steps, verdict: str, root: str) -> Dict[str, Any]:
    return {
        "item_id": p["item_id"],
        "title": p["title"],
        "cell": layering.cell_of(p),
        "quality_score": layering.quality_score(p),
        "chain": steps,
        "verdict": verdict,
        "root_cause": root,
        "actions": _actions(verdict),
    }


def _actions(verdict: str) -> List[str]:
    return {
        "DATA_ISSUE": ["优先修复 CSPU 聚合关系，重新回灌销量/评分", "数据修复前不参与任何流量优化动作"],
        "PRODUCT_ISSUE": ["排查差评与素材，补齐主图/短视频/参数", "优化价格竞争力与售后承诺，重建转化"],
        "STRATEGY_NORMAL": ["无需干预，观察下一周期档位变化", "若连续两周期降档，按商品优化方案处理"],
        "INCIDENT": ["提工单排查曝光链路是否异常", "核对是否被误入低质池或风控拦截"],
        "NORMAL": ["维持现状，按周度复盘跟踪"],
    }[verdict]
