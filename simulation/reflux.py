"""低质池回流合规判定：14 天巡检 + 90 天最多 2 次，规则刚性执行。

判定顺序（顺序即优先级，先命中先返回）：
1. CSPU 未通过 → DATA_BLOCKED（数据问题优先于资格问题）
2. 90 天窗口内已回流 ≥2 次 → LOCKED（无特例）
3. 距上次巡检不足 14 天 → NOT_DUE
4. 质量未达标 → NOT_READY
5. 全部通过 → PASS
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Dict, List

from . import cspu as cspu_mod
from . import dataio, layering
from .config import GUARDRAIL, REFLUX


def _d(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def judge(item_id: str,
          as_of: str | None = None,
          products: List[Dict[str, Any]] | None = None,
          ledger: Dict[str, List[Dict[str, str]]] | None = None,
          cspu_result: Dict[str, Any] | None = None) -> Dict[str, Any]:
    products = products if products is not None else dataio.load_products()
    ledger = ledger if ledger is not None else dataio.load_ledger()
    cspu_result = cspu_result or cspu_mod.check(products)
    as_of = as_of or dataio.load_baseline()["as_of"]
    today = _d(as_of)

    p = next((x for x in products if x["item_id"] == item_id), None)
    if p is None:
        raise KeyError("未找到商品 %s" % item_id)

    window_start = today - timedelta(days=GUARDRAIL["reflux_window_days"])
    records = [r for r in ledger.get(item_id, []) if _d(r["date"]) >= window_start]
    passed = [r for r in records if r["result"] == "passed"]
    used = len(passed)
    remaining = max(0, GUARDRAIL["reflux_max_in_window"] - used)
    last_date = max((_d(r["date"]) for r in records), default=None)
    cycle_days = GUARDRAIL["inspection_cycle_days"]

    base = {
        "item_id": item_id,
        "title": p["title"],
        "as_of": as_of,
        "window_start": window_start.isoformat(),
        "records_in_window": records,
        "used": used,
        "remaining": remaining,
        "rating": p["rating"],
        "cvr_7d": p["cvr_7d"],
        "cell": layering.cell_of(p),
    }

    st, msg = cspu_mod.status_of(item_id, cspu_result)
    if st != "OK":
        return _pack(base, "DATA_BLOCKED", msg, "先修复 CSPU 聚合数据，再进入回流评审")

    if used >= GUARDRAIL["reflux_max_in_window"]:
        reset_at = (min(_d(r["date"]) for r in passed) + timedelta(days=GUARDRAIL["reflux_window_days"])).isoformat()
        return _pack(base, "LOCKED",
                     "90 天窗口内已回流 %d 次，达到上限，无任何特例" % used,
                     "锁定治理状态，最早可于 %s 后重新具备资格" % reset_at)

    if last_date and (today - last_date).days < cycle_days:
        next_at = (last_date + timedelta(days=cycle_days)).isoformat()
        return _pack(base, "NOT_DUE",
                     "距上次巡检 %d 天，未满 %d 天周期" % ((today - last_date).days, cycle_days),
                     "下次巡检日期 %s" % next_at)

    peers = [x["cvr_7d"] for x in products if x["category"] == p["category"]]
    if len(peers) < 3:            # 类目样本不足时退回全站均值，避免单样本自比
        peers = [x["cvr_7d"] for x in products]
    peer_cvr = sum(peers) / len(peers) if peers else 0.0
    if p["rating"] < REFLUX["rating_floor"]:
        return _pack(base, "NOT_READY", "评分 %.1f 低于 %.1f 门槛" % (p["rating"], REFLUX["rating_floor"]),
                     "继续留在低质池，优化口碑后参与下一轮巡检")
    cvr_drop = (p["cvr_prev_7d"] - p["cvr_7d"]) / p["cvr_prev_7d"] if p["cvr_prev_7d"] else 0.0
    if cvr_drop >= REFLUX["cvr_trend_drop"]:
        return _pack(base, "NOT_READY",
                     "转化率环比下滑 %.1f%%，趋势未企稳" % (cvr_drop * 100),
                     "先止跌再参与下一轮巡检，避免回流后二次入池")
    if p["cvr_7d"] < max(peer_cvr, REFLUX["cvr_floor"]):
        return _pack(base, "NOT_READY",
                     "转化率 %.2f%% 低于类目均值 %.2f%%" % (p["cvr_7d"] * 100, peer_cvr * 100),
                     "提升转化效率后参与下一轮巡检")

    return _pack(base, "PASS",
                 "评分与转化均达标，剩余回流次数 %d 次，规则允许回流" % remaining,
                 "可提交回流申请，回流后 90 天窗口计数 +1，最终由人工确认")


def _pack(base: Dict[str, Any], verdict: str, reason: str, next_step: str) -> Dict[str, Any]:
    out = dict(base)
    out.update({"verdict": verdict, "reason": reason, "next_step": next_step,
                "rule": "90 天内最多回流 %d 次；每 %d 天自动巡检一次"
                        % (GUARDRAIL["reflux_max_in_window"], GUARDRAIL["inspection_cycle_days"])})
    return out


def inspect_all(as_of: str | None = None) -> List[Dict[str, Any]]:
    ledger = dataio.load_ledger()
    return [judge(item_id, as_of=as_of, ledger=ledger) for item_id in sorted(ledger)]
