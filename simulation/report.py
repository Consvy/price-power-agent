"""结果渲染：把结构化结果转成可直接贴进文档 / 日报的 Markdown。"""

from __future__ import annotations

from typing import Any, Dict, List


def _pct(x: float) -> str:
    return "%.2f%%" % (x * 100)


def cspu_block(res: Dict[str, Any]) -> str:
    lines = ["### CSPU 校验", ""]
    if res["ok"]:
        lines.append("全部商品聚合关系正常，无脏数据。")
        return "\n".join(lines)
    lines.append("| 类型 | CSPU | 涉及商品 | 证据 | 处置 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for i in res["issues"]:
        lines.append("| %s | %s | %s | %s | %s |"
                     % ("错聚" if i["type"] == "OVER_MERGE" else "漏聚",
                        i["cspu_id"], "、".join(i["suspects"]), i["evidence"], i["action"]))
    lines.append("")
    lines.append("- 隔离（错聚脏数据）：%s" % ("、".join(res["blocked"]) or "无"))
    lines.append("- 待修复（漏聚合并）：%s" % ("、".join(res["pending_fix"]) or "无"))
    return "\n".join(lines)


def layer_block(layers: Dict[str, Any]) -> str:
    lines = ["### 人货分层", "", "| 商品 | 价格层 | 质量分 | 质量层 | 矩阵单元 | 置信度 |",
             "| --- | --- | --- | --- | --- | --- |"]
    for it in layers["items"]:
        lines.append("| %s %s | %s | %.2f | %s | %s | %s |"
                     % (it["item_id"], it["title"], it["price_tier"], it["quality_score"],
                        it["quality_tier"], it["cell"], it["confidence"]))
    return "\n".join(lines)


def simulate_block(r: Dict[str, Any]) -> str:
    b, s, loss = r["baseline"], r["simulated"], r["loss"]
    verdict = "✅ 可上线（待人工确认）" if r["verdict"] == "PASS" else "⛔ 驳回，损耗超护栏"
    lines = [
        "### 策略仿真",
        "",
        "- 调整对象：%s，步长 %d 档" % ("、".join(r["boost_cells"]) or "无", r["step"]),
        "- 参与仿真商品：%d 个；排除：%d 个" % (r["eligible_items"], len(r["excluded_items"])),
        "",
        "| 指标 | 基线 | 仿真后 | 变化 |",
        "| --- | --- | --- | --- |",
        "| 订单量 | %.0f | %.0f | %+.2f%% |" % (b["orders"], s["orders"], (s["orders"] / b["orders"] - 1) * 100 if b["orders"] else 0),
        "| GMV | %.0f | %.0f | %+.2f%% |" % (b["gmv"], s["gmv"], (s["gmv"] / b["gmv"] - 1) * 100 if b["gmv"] else 0),
        "| OPU | %.4f | %.4f | %+.2f%% |" % (b["opu"], s["opu"], (s["opu"] / b["opu"] - 1) * 100 if b["opu"] else 0),
        "| GPU | %.2f | %.2f | %+.2f%% |" % (b["gpu"], s["gpu"], (s["gpu"] / b["gpu"] - 1) * 100 if b["gpu"] else 0),
        "| 千元档（≤1000元）订单占比 | %s | %s | %+.2fpp |" % (_pct(b["low_price_order_share"]), _pct(s["low_price_order_share"]),
                                              (s["low_price_order_share"] - b["low_price_order_share"]) * 100),
        "",
        "- 护栏：OPU 损耗 %s，GPU 损耗 %s，上限 %s → **%s**"
        % (_pct(loss["opu"]), _pct(loss["gpu"]), _pct(r["limit"]), verdict),
    ]
    for w in r.get("warnings", []):
        lines.append("- ⚠️ %s" % w)
    if r["excluded_items"]:
        lines.append("- 排除明细：%s" % "；".join("%s（%s）" % (e["item_id"], e["reason"]) for e in r["excluded_items"]))
    return "\n".join(lines)


def diagnose_block(r: Dict[str, Any]) -> str:
    lines = ["### 异常诊断 · %s" % r["item_id"], "",
             "商品：%s（%s，质量分 %.2f）" % (r["title"], r["cell"], r["quality_score"]), "",
             "| 链路 | 状态 | 证据 |", "| --- | --- | --- |"]
    for s in r["chain"]:
        lines.append("| %s | %s | %s |" % (s["link"], "断点" if s["status"] == "BROKEN" else "正常", s["evidence"]))
    lines += ["", "- 判定：**%s** — %s" % (r["verdict"], r["root_cause"]), "- 建议："]
    lines += ["  %d. %s" % (i + 1, a) for i, a in enumerate(r["actions"])]
    return "\n".join(lines)


def reflux_block(rows: List[Dict[str, Any]]) -> str:
    lines = ["### 低质池回流合规", "", "| 商品 | 已回流 | 剩余 | 评分 | 判定 | 说明 |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        lines.append("| %s %s | %d | %d | %.1f | %s | %s |"
                     % (r["item_id"], r["title"], r["used"], r["remaining"], r["rating"], r["verdict"], r["reason"]))
    return "\n".join(lines)


def review_block(r: Dict[str, Any]) -> str:
    lines = ["### 周期复盘", "",
             "商品 %d 个，总曝光 %d，总 GMV %.0f" % (r["total_items"], r["total_impressions"], r["total_gmv"]), "",
             "| 档位 | 商品数 | 样本占比 | 曝光占比 | GMV占比 | CTR×CR | 平均boost |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for t in r["tiers"]:
        lines.append("| %s | %d | %s | %s | %s | %.4f | %.2f |"
                     % (t["tier"], t["items"], _pct(t["sample_share"]), _pct(t["impression_share"]),
                        _pct(t["gmv_share"]), t["ctr_cvr"], t["avg_boost"]))
    lines.append("")
    if r["problems"]:
        lines.append("**发现的问题：**")
        for p in r["problems"]:
            lines.append("- [%s] %s：%s" % (p["type"], p["tier"], p["detail"]))
    else:
        lines.append("未发现档位失衡或劣质残留。")
    lines += ["", "**迭代建议：**"] + ["%d. %s" % (i + 1, s) for i, s in enumerate(r["suggestions"])]
    return "\n".join(lines)


def guard_block(r: Dict[str, Any]) -> str:
    lines = ["### 答疑风控", "", "- 识别意图：`%s`" % r["intent"],
             "- 口径自检：%s" % ("通过" if r["compliance"]["passed"] else "拦截 %d 项" % len(r["compliance"]["violations"])),
             "", r["answer"]]
    return "\n".join(lines)


def inspection_block(r: Dict[str, Any]) -> str:
    s = r["summary"]
    lines = ["# 日级合规巡检报告 · %s" % r["as_of"], "",
             "**概览**：商品 %d 个｜CSPU 异常 %d 项｜隔离 %d 个｜待修复 %d 个｜回流锁定 %d 个｜异常商品 %d 个"
             % (s["items"], s["cspu_issues"], s["blocked"], s["pending_fix"], s["reflux_locked"], s["abnormal_items"]),
             "", cspu_block(r["cspu"]), "", layer_block(r["layers"]), "",
             reflux_block(r["reflux"]), ""]
    if r["abnormal"]:
        lines.append("### 异常商品")
        for d in r["abnormal"]:
            lines.append("- %s：%s（%s）" % (d["item_id"], d["root_cause"], d["verdict"]))
    return "\n".join(lines)
