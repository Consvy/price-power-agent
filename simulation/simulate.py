"""策略仿真：boost 调整后的大盘 OPU/GPU 推演与 1% 护栏校验。

模型说明（可解释、可复现，不依赖任何外部服务）：
1. 参与仿真的商品池 = 通过 CSPU 校验 且 非冷启动。
2. 曝光按矩阵单元 (S,Q) 重新分配：new_share ∝ 现有曝光 × 相对 boost 系数。
3. 订单 = 曝光 × CTR × CVR；GMV = 订单 × 价格。
4. OPU = 总订单 / 大盘用户数；GPU = 总 GMV / 大盘用户数。
5. 损耗 = max(0, 1 - 新值/基线值)，取 OPU、GPU 两者较大值，超过 1% 直接驳回。
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List

from . import cspu as cspu_mod
from . import dataio, layering
from .config import BOOST_STEP_DELTA, GUARDRAIL, PRICE


def run(products: List[Dict[str, Any]] | None = None,
        boost_cells: List[str] | None = None,
        step: int = 1,
        users: int | None = None,
        cspu_result: Dict[str, Any] | None = None) -> Dict[str, Any]:
    products = products if products is not None else dataio.load_products()
    cspu_result = cspu_result or cspu_mod.check(products)
    users = users or dataio.load_baseline()["users"]
    boost_cells = boost_cells or []

    eligible = [p for p in products
                if p["item_id"] not in cspu_result["blocked"]
                and p["item_id"] not in cspu_result["pending_fix"]
                and not layering.is_cold_start(p)]
    excluded = [p for p in products if p not in eligible]

    cells = defaultdict(float)
    for p in eligible:
        cells[layering.cell_of(p)] += p["impressions_7d"]
    total_imp = sum(cells.values())

    # 相对 boost：目标单元放大 (1+delta)^step
    rel = {c: 1.0 for c in cells}
    for c in boost_cells:
        if c in rel:
            rel[c] *= (1 + BOOST_STEP_DELTA) ** step

    weighted = {c: cells[c] * rel[c] for c in cells}
    new_total_w = sum(weighted.values())
    cell_factor = {c: (total_imp * weighted[c] / new_total_w) / cells[c] for c in cells}

    base_orders = base_gmv = new_orders = new_gmv = 0.0
    low_base = low_new = 0.0
    low_ceiling = PRICE["low_price_ceiling"]
    detail = []
    for p in eligible:
        c = layering.cell_of(p)
        imp_b = float(p["impressions_7d"])
        imp_n = imp_b * cell_factor[c]
        o_b = imp_b * p["ctr_7d"] * p["cvr_7d"]
        o_n = imp_n * p["ctr_7d"] * p["cvr_7d"]
        g_b, g_n = o_b * p["price"], o_n * p["price"]
        base_orders += o_b
        base_gmv += g_b
        new_orders += o_n
        new_gmv += g_n
        if p["price"] <= low_ceiling:
            low_base += o_b
            low_new += o_n
        detail.append({
            "item_id": p["item_id"],
            "cell": c,
            "impression_delta": round((imp_n - imp_b) / imp_b, 4) if imp_b else 0.0,
            "order_delta": round((o_n - o_b) / o_b, 4) if o_b else 0.0,
        })

    opu_b, opu_n = base_orders / users, new_orders / users
    gpu_b, gpu_n = base_gmv / users, new_gmv / users
    loss_opu = max(0.0, 1 - opu_n / opu_b) if opu_b else 0.0
    loss_gpu = max(0.0, 1 - gpu_n / gpu_b) if gpu_b else 0.0
    max_loss = max(loss_opu, loss_gpu)
    limit = GUARDRAIL["opu_gpu_loss_limit"]

    warnings = []
    for c in boost_cells:
        if c not in cells:
            warnings.append("目标单元 %s 无可仿真商品（不存在，或该单元商品已被排除）" % c)

    cell_rows = []
    for c in sorted(cells):
        cell_rows.append({
            "cell": c,
            "impressions": int(cells[c]),
            "base_boost": layering.base_boost(c),
            "relative_boost": round(rel[c], 4),
            "impression_share": round(cells[c] / total_imp, 4),
            "new_impression_share": round(cells[c] * cell_factor[c] / total_imp, 4),
        })

    return {
        "boost_cells": boost_cells,
        "step": step,
        "users": users,
        "eligible_items": len(eligible),
        "excluded_items": [{"item_id": p["item_id"], "reason": _exclude_reason(p, cspu_result)}
                           for p in excluded],
        "baseline": {
            "opu": round(opu_b, 4),
            "gpu": round(gpu_b, 2),
            "orders": round(base_orders, 1),
            "gmv": round(base_gmv, 2),
            "low_price_order_share": round(low_base / base_orders, 4) if base_orders else 0.0,
        },
        "simulated": {
            "opu": round(opu_n, 4),
            "gpu": round(gpu_n, 2),
            "orders": round(new_orders, 1),
            "gmv": round(new_gmv, 2),
            "low_price_order_share": round(low_new / new_orders, 4) if new_orders else 0.0,
        },
        "loss": {"opu": round(loss_opu, 5), "gpu": round(loss_gpu, 5), "max": round(max_loss, 5)},
        "limit": limit,
        "verdict": "PASS" if max_loss <= limit else "REJECT",
        "cells": cell_rows,
        "warnings": warnings,
        "detail": detail,
    }


def _exclude_reason(p: Dict[str, Any], cspu_result: Dict[str, Any]) -> str:
    if p["item_id"] in cspu_result["blocked"]:
        return "CSPU 错聚脏数据"
    if p["item_id"] in cspu_result["pending_fix"]:
        return "CSPU 漏聚待合并"
    if layering.is_cold_start(p):
        return "冷启动，分层置信度低"
    return "未纳入"


def parse_cell(text: str) -> str:
    """把 s1-q1 / S1Q1 之类的输入规范成 S1-Q1。"""
    t = text.strip().upper().replace(" ", "")
    if "-" not in t and len(t) >= 4:
        t = t[:2] + "-" + t[2:]
    return t
