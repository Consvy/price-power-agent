"""总控调度：意图识别 → 路由到对应子 Agent → 汇总结构化结论。

这是「不是 Workflow」的具体实现：没有固定步骤，按输入动态决定调用哪几个能力。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import cspu as cspu_mod
from . import dataio, diagnose, guard, layering, reflux, review, simulate


def dispatch(text: str) -> Dict[str, Any]:
    """自然语言入口：一句话进来，自动判定走哪条链路。"""
    t = text.lower()

    if any(k in t for k in ["巡检", "日报", "全量"]):
        return {"route": "daily_inspection", "result": daily_inspection()}
    if any(k in t for k in ["仿真", "上线", "boost", "调档", "上调"]):
        cells = _extract_cells(text)
        step = 1 if "一档" in text or "1档" in text else 1
        return {"route": "simulate", "result": simulate.run(boost_cells=cells or ["S1-Q1"], step=step)}
    if any(k in t for k in ["回流", "低质池"]):
        ids = guard.ITEM_ID_RE.findall(text.upper())
        if ids:
            return {"route": "reflux", "result": reflux.judge(ids[0])}
        return {"route": "reflux", "result": reflux.inspect_all()}
    if any(k in t for k in ["复盘", "周报", "档位"]):
        return {"route": "review", "result": review.review()}
    ids = guard.ITEM_ID_RE.findall(text.upper())
    if ids and any(k in t for k in ["为什么", "异常", "下跌", "没流量", "诊断"]):
        return {"route": "diagnose", "result": diagnose.diagnose(ids[0])}

    return {"route": "guard", "result": guard.answer(text)}


def _extract_cells(text: str) -> List[str]:
    out = []
    for token in text.upper().replace("，", " ").replace(",", " ").split():
        token = token.strip()
        if len(token) in (4, 5) and token[0] == "S" and "Q" in token:
            out.append(simulate.parse_cell(token))
    return out


def daily_inspection(as_of: Optional[str] = None) -> Dict[str, Any]:
    products = dataio.load_products()
    cspu_res = cspu_mod.check(products)
    layers = layering.layer_all(products)
    reflux_res = reflux.inspect_all(as_of)
    diag = [diagnose.diagnose(p["item_id"], products, cspu_res) for p in products]
    abnormal = [d for d in diag if d["verdict"] != "NORMAL"]

    return {
        "as_of": as_of or dataio.load_baseline()["as_of"],
        "cspu": cspu_res,
        "layers": layers,
        "reflux": reflux_res,
        "abnormal": abnormal,
        "summary": {
            "items": len(products),
            "cspu_issues": len(cspu_res["issues"]),
            "blocked": len(cspu_res["blocked"]),
            "pending_fix": len(cspu_res["pending_fix"]),
            "reflux_locked": sum(1 for r in reflux_res if r["verdict"] == "LOCKED"),
            "reflux_pass": sum(1 for r in reflux_res if r["verdict"] == "PASS"),
            "abnormal_items": len(abnormal),
        },
    }
