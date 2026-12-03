"""人货分层：商品质量 6 档 + 用户价格敏感度 3 档，组合成 3×6 矩阵单元。"""

from __future__ import annotations

from typing import Any, Dict, Tuple

from .config import BOOST_MATRIX, COLD_START, QUALITY, SENSITIVITY


def _clip(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def quality_score(p: Dict[str, Any]) -> float:
    w = QUALITY["weights"]
    sales = _clip(p["sales_30d"] / float(QUALITY["sales_cap"]))
    rating = _clip((p["rating"] - QUALITY["rating_floor"]) / QUALITY["rating_span"])
    cvr = _clip(p["cvr_7d"] / QUALITY["cvr_cap"])
    ctr = _clip(p["ctr_7d"] / QUALITY["ctr_cap"])
    return round(w["sales"] * sales + w["rating"] * rating + w["cvr"] * cvr + w["ctr"] * ctr, 4)


def quality_tier(score: float) -> str:
    for tier, threshold in QUALITY["tiers"]:
        if score >= threshold:
            return tier
    return QUALITY["fallback_tier"]


def sensitivity_score(seg: Dict[str, Any]) -> float:
    w = SENSITIVITY["weights"]
    low_price = _clip(seg["low_price_order_ratio"])
    coupon = _clip(seg["coupon_rate"])
    compare = _clip(seg["compare_actions_per_order"] / SENSITIVITY["compare_cap"])
    return round(w["low_price_order_ratio"] * low_price + w["coupon_rate"] * coupon
                 + w["compare_actions"] * compare, 4)


def sensitivity_tier(seg: Dict[str, Any]) -> str:
    score = sensitivity_score(seg)
    for tier, threshold in SENSITIVITY["tiers"]:
        if score >= threshold:
            return tier
    return SENSITIVITY["fallback_tier"]


def is_cold_start(p: Dict[str, Any]) -> bool:
    return p["launch_days"] < COLD_START["launch_days"] or p["sales_30d"] < COLD_START["sales_30d"]


def cell_of(p: Dict[str, Any]) -> str:
    """商品所属矩阵单元，形如 S1-Q2。"""
    return "%s-%s" % (p["price_tier"], quality_tier(quality_score(p)))


def base_boost(cell: str) -> float:
    s, q = cell.split("-")
    return BOOST_MATRIX.get(s, {}).get(q, 1.0)


def layer_all(products) -> Dict[str, Any]:
    rows = []
    for p in products:
        score = quality_score(p)
        tier = quality_tier(score)
        rows.append({
            "item_id": p["item_id"],
            "title": p["title"],
            "price_tier": p["price_tier"],
            "quality_score": score,
            "quality_tier": tier,
            "cell": "%s-%s" % (p["price_tier"], tier),
            "cold_start": is_cold_start(p),
            "confidence": "低" if is_cold_start(p) else "高",
        })
    return {"items": rows}
