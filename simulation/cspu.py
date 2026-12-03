"""CSPU 同款聚合校验。

两条判定线：
1. 错聚（OVER_MERGE）：同一 CSPU 内混入非同款，按「多数派模型 + 价格离群」定位嫌疑商品，
   只隔离嫌疑商品，同 CSPU 其余商品仍可正常参与策略（避免整池误伤）。
2. 漏聚（UNDER_MERGE）：不同 CSPU 下同一品牌、同一型号或标题高度相似且价格接近，
   判定为同款被拆分，两侧均标记为「待修复」，不参与流量推演。
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Set, Tuple

from . import dataio
from .config import CSPU

_CLEAN_RE = re.compile(r"[^0-9a-zA-Z\u4e00-\u9fff]+")


def _tokens(title: str) -> Set[str]:
    cleaned = _CLEAN_RE.sub(" ", title.lower())
    out = set()
    for tok in cleaned.split():
        if len(tok) >= CSPU["min_token_len"] and tok not in CSPU["stopwords"]:
            out.add(tok)
    return out


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def _norm_model(item: Dict[str, Any]) -> str:
    return _CLEAN_RE.sub("", str(item.get("model", "")).lower())


def check(products: List[Dict[str, Any]] | None = None) -> Dict[str, Any]:
    """返回 {issues, blocked, pending_fix, ok}。"""
    products = products if products is not None else dataio.load_products()
    by_cspu: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in products:
        by_cspu[p["cspu_id"]].append(p)

    issues: List[Dict[str, Any]] = []
    blocked: Set[str] = set()
    pending_fix: Set[str] = set()

    # ---------- 错聚 ----------
    for cspu_id, items in by_cspu.items():
        if len(items) < 2:
            continue
        models = Counter(_norm_model(i) for i in items)
        brands = {i["brand"] for i in items}
        prices = sorted(i["price"] for i in items)
        price_ratio = prices[-1] / prices[0] if prices[0] else 1.0

        reason = []
        if len(models) > 1:
            reason.append("同一 CSPU 内存在 %d 种型号" % len(models))
        if len(brands) > 1:
            reason.append("同一 CSPU 内混入 %d 个品牌" % len(brands))
        if price_ratio > CSPU["over_merge_price_ratio"]:
            reason.append("最高价/最低价=%.2f 超阈值 %.1f" % (price_ratio, CSPU["over_merge_price_ratio"]))
        if not reason:
            continue

        majority_model, _ = models.most_common(1)[0]
        median_price = prices[len(prices) // 2]
        suspects = []
        for i in items:
            off_model = _norm_model(i) != majority_model
            off_price = median_price and (i["price"] / median_price > CSPU["over_merge_price_ratio"]
                                          or median_price / i["price"] > CSPU["over_merge_price_ratio"])
            if off_model or off_price:
                suspects.append(i["item_id"])
        if not suspects:                       # 无法定位离群成员，整池隔离
            suspects = [i["item_id"] for i in items]

        blocked.update(suspects)
        issues.append({
            "type": "OVER_MERGE",
            "cspu_id": cspu_id,
            "suspects": sorted(suspects),
            "members": sorted(i["item_id"] for i in items),
            "evidence": "；".join(reason),
            "action": "隔离嫌疑商品，CSPU 关系重新聚类后回灌",
        })

    # ---------- 漏聚 ----------
    n = len(products)
    for a in range(n):
        for b in range(a + 1, n):
            x, y = products[a], products[b]
            if x["cspu_id"] == y["cspu_id"] or x["brand"] != y["brand"]:
                continue
            same_model = _norm_model(x) and _norm_model(x) == _norm_model(y)
            jac = _jaccard(_tokens(x["title"]), _tokens(y["title"]))
            ratio = max(x["price"], y["price"]) / min(x["price"], y["price"])
            if not same_model and jac < CSPU["under_merge_title_jaccard"]:
                continue
            if ratio > CSPU["under_merge_price_ratio"]:
                continue
            pair = sorted([x["item_id"], y["item_id"]])
            if any(set(pair) <= set(i.get("members", [])) for i in issues if i["type"] == "UNDER_MERGE"):
                continue
            pending_fix.update(pair)
            issues.append({
                "type": "UNDER_MERGE",
                "cspu_id": "%s / %s" % (x["cspu_id"], y["cspu_id"]),
                "suspects": pair,
                "members": pair,
                "evidence": "同品牌同款被拆分为两个聚合单元（标题相似度 %.2f，价格比 %.2f）" % (jac, ratio),
                "action": "合并为同一 CSPU，历史销量/评分/比价数据回灌后重算",
            })

    return {
        "issues": issues,
        "blocked": sorted(blocked),
        "pending_fix": sorted(pending_fix),
        "ok": not issues,
    }


def status_of(item_id: str, result: Dict[str, Any]) -> Tuple[str, str]:
    """返回 (状态码, 说明)。状态码：OK / BLOCKED / PENDING_FIX。"""
    if item_id in result["blocked"]:
        return "BLOCKED", "CSPU 错聚脏数据，禁止参与分层与流量推演"
    if item_id in result["pending_fix"]:
        return "PENDING_FIX", "CSPU 漏聚待合并，比价与流量数据失真，暂不纳入调控池"
    return "OK", "CSPU 校验通过"
