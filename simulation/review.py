"""周期复盘：按档位汇总样本、曝光、转化、GMV，识别档位失衡与劣质残留。"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List

from . import cspu as cspu_mod
from . import dataio, layering
from .config import REVIEW


def review(products: List[Dict[str, Any]] | None = None,
           cspu_result: Dict[str, Any] | None = None) -> Dict[str, Any]:
    products = products if products is not None else dataio.load_products()
    cspu_result = cspu_result or cspu_mod.check(products)

    total_imp = sum(p["impressions_7d"] for p in products)
    total_gmv = sum(p["impressions_7d"] * p["ctr_7d"] * p["cvr_7d"] * p["price"] for p in products)

    buckets = defaultdict(list)
    for p in products:
        buckets[layering.quality_tier(layering.quality_score(p))].append(p)

    rows = []
    for tier in ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6"]:
        items = buckets.get(tier, [])
        imp = sum(p["impressions_7d"] for p in items)
        gmv = sum(p["impressions_7d"] * p["ctr_7d"] * p["cvr_7d"] * p["price"] for p in items)
        orders = sum(p["impressions_7d"] * p["ctr_7d"] * p["cvr_7d"] for p in items)
        rows.append({
            "tier": tier,
            "items": len(items),
            "sample_share": round(len(items) / len(products), 4),
            "impression_share": round(imp / total_imp, 4) if total_imp else 0.0,
            "gmv_share": round(gmv / total_gmv, 4) if total_gmv else 0.0,
            "ctr_cvr": round(orders / imp, 5) if imp else 0.0,
            "avg_boost": round(sum(layering.base_boost(layering.cell_of(p)) for p in items) / len(items), 3)
            if items else 0.0,
        })

    problems = []
    for r in rows:
        if r["items"] == 0:
            continue
        if r["tier"] in ("Q1", "Q2", "Q3", "Q4") and \
                r["impression_share"] < r["sample_share"] * REVIEW["imbalance_share_ratio"]:
            problems.append({"type": "流量倾斜不足", "tier": r["tier"],
                             "detail": "样本占比 %.1f%%，曝光占比仅 %.1f%%"
                                       % (r["sample_share"] * 100, r["impression_share"] * 100)})
        if r["tier"] in ("Q5", "Q6") and r["impression_share"] > r["sample_share"] * 1.2:
            problems.append({"type": "低质档曝光偏高", "tier": r["tier"],
                             "detail": "曝光占比 %.1f%% 高于样本占比 %.1f%%，尾部商品在吃流量"
                                       % (r["impression_share"] * 100, r["sample_share"] * 100)})
        if r["tier"] in ("Q5", "Q6") and r["avg_boost"] > REVIEW["residual_boost_limit"]:
            problems.append({"type": "劣质残留", "tier": r["tier"],
                             "detail": "尾部档位平均 boost %.2f 高于基准，存在低质商品吃流量"
                                       % r["avg_boost"]})
    if total_imp and rows[5]["impression_share"] > rows[0]["impression_share"]:
        problems.append({"type": "档位倒挂", "tier": "Q1/Q6",
                         "detail": "尾部档位曝光占比 %.1f%% 高于头部 %.1f%%"
                                   % (rows[5]["impression_share"] * 100, rows[0]["impression_share"] * 100)})

    return {
        "total_items": len(products),
        "total_impressions": total_imp,
        "total_gmv": round(total_gmv, 2),
        "tiers": rows,
        "problems": problems,
        "cspu_issue_count": len(cspu_result["issues"]),
        "suggestions": _suggestions(problems),
    }


def _suggestions(problems: List[Dict[str, Any]]) -> List[str]:
    kinds = {p["type"] for p in problems}
    out = []
    if "流量倾斜不足" in kinds:
        out.append("上调对应档位 boost 一档，需先跑仿真确认大盘损耗 ≤1%")
    if "劣质残留" in kinds:
        out.append("尾部档位 boost 压回 1.0 以下，并加速低质池入池巡检")
    if "档位倒挂" in kinds:
        out.append("重算分层阈值，排查是否存在评分/转化数据回灌延迟")
    if not out:
        out.append("当前分层结构健康，维持现有 boost 矩阵，观察下一周期")
    return out
