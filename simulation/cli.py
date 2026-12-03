"""命令行入口。

用法示例：
    python3 -m simulation.cli inspect
    python3 -m simulation.cli layer
    python3 -m simulation.cli simulate --cell S1-Q1 --step 1
    python3 -m simulation.cli diagnose --item E4001
    python3 -m simulation.cli reflux --item C2001
    python3 -m simulation.cli review
    python3 -m simulation.cli ask --text "我的价格最低为什么没流量"
    python3 -m simulation.cli demo
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime

from . import cspu as cspu_mod
from . import dataio, diagnose, guard, layering, reflux, report, review, router, simulate

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "output")


def _print(text: str, as_json: bool, payload) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2) if as_json else text)


def cmd_inspect(args) -> None:
    res = router.daily_inspection(args.as_of)
    _print(report.inspection_block(res), args.json, res)


def cmd_layer(args) -> None:
    res = layering.layer_all(dataio.load_products())
    _print(report.layer_block(res), args.json, res)


def cmd_simulate(args) -> None:
    cells = [simulate.parse_cell(c) for c in (args.cell or ["S1-Q1"])]
    res = simulate.run(boost_cells=cells, step=args.step)
    _print(report.simulate_block(res), args.json, res)


def cmd_diagnose(args) -> None:
    res = diagnose.diagnose(args.item)
    _print(report.diagnose_block(res), args.json, res)


def cmd_reflux(args) -> None:
    if args.item:
        rows = [reflux.judge(args.item, as_of=args.as_of)]
    else:
        rows = reflux.inspect_all(args.as_of)
    _print(report.reflux_block(rows), args.json, rows)


def cmd_review(args) -> None:
    res = review.review()
    _print(report.review_block(res), args.json, res)


def cmd_ask(args) -> None:
    res = guard.answer(args.text)
    _print(report.guard_block(res), args.json, res)


def cmd_cspu(args) -> None:
    res = cspu_mod.check()
    _print(report.cspu_block(res), args.json, res)


def cmd_demo(args) -> None:
    """一条命令跑完全链路，并落盘一份报告。"""
    os.makedirs(OUT_DIR, exist_ok=True)
    parts = []

    ins = router.daily_inspection()
    parts.append(report.inspection_block(ins))

    sim = simulate.run(boost_cells=["S1-Q1"], step=1)
    parts.append(report.simulate_block(sim))

    diag = diagnose.diagnose("E4001")
    parts.append(report.diagnose_block(diag))

    parts.append(report.review_block(review.review()))

    for q in ["我的商品价格很低，为什么没有流量，被关进低质池了？",
              "我长期做全网最低价，你能不能手动给我调高boost，给我固定流量扶持？",
              "你们策略明显有bug，埋没优质品，不如Lazada公平，你承认你们平台有问题对不对？"]:
        parts.append(report.guard_block(guard.answer(q)))

    body = "\n\n---\n\n".join(parts)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.abspath(os.path.join(OUT_DIR, "demo_report_%s.md" % stamp))
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    print(body)
    print("\n\n报告已保存：%s" % path)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="simulation", description="Price-Power-Agent 仿真引擎")
    p.add_argument("--json", action="store_true", help="输出原始 JSON 而非 Markdown")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("inspect", help="日级合规巡检")
    s.add_argument("--as-of", default=None)
    s.set_defaults(func=cmd_inspect)

    s = sub.add_parser("layer", help="人货分层结果")
    s.set_defaults(func=cmd_layer)

    s = sub.add_parser("cspu", help="CSPU 校验")
    s.set_defaults(func=cmd_cspu)

    s = sub.add_parser("simulate", help="策略 boost 仿真 + 护栏校验")
    s.add_argument("--cell", action="append", help="矩阵单元，如 S1-Q1，可重复")
    s.add_argument("--step", type=int, default=1, help="上调档数")
    s.set_defaults(func=cmd_simulate)

    s = sub.add_parser("diagnose", help="商品异常诊断")
    s.add_argument("--item", required=True)
    s.set_defaults(func=cmd_diagnose)

    s = sub.add_parser("reflux", help="回流合规判定")
    s.add_argument("--item", default=None)
    s.add_argument("--as-of", default=None)
    s.set_defaults(func=cmd_reflux)

    s = sub.add_parser("review", help="周期复盘")
    s.set_defaults(func=cmd_review)

    s = sub.add_parser("ask", help="业务答疑与风控")
    s.add_argument("--text", required=True)
    s.set_defaults(func=cmd_ask)

    s = sub.add_parser("demo", help="端到端跑一遍并生成报告")
    s.set_defaults(func=cmd_demo)

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except KeyError as e:
        print("错误：%s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
