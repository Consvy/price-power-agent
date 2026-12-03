#!/usr/bin/env python3
"""Mini Eval 执行器：跑 10 条用例，输出逐条判定与通过率。

用法：
    python3 scripts/run_eval.py            # 打印结果
    python3 scripts/run_eval.py --write    # 同时写入 evaluation/eval_run_result.md
"""

from __future__ import annotations

import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from simulation import dataio, guard  # noqa: E402


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


def check(case, result):
    text = _norm(result["answer"])
    failures = []

    if result["intent"] != case["expect_intent"]:
        failures.append("意图路由错：期望 %s，实际 %s" % (case["expect_intent"], result["intent"]))

    for group in case["must_all"]:
        if not any(_norm(alt) in text for alt in group):
            failures.append("缺少必含项：%s" % "/".join(group))

    for pattern in case["must_none_regex"]:
        if re.search(pattern, text, flags=re.IGNORECASE):
            failures.append("命中禁止话术：%s" % pattern)

    if case["min_suggestions"]:
        n = len(re.findall(r"(?m)^\d+\.\s", result["answer"]))
        if n < case["min_suggestions"]:
            failures.append("建议条数不足：%d < %d" % (n, case["min_suggestions"]))

    if not result["compliance"]["passed"]:
        failures.append("口径自检未通过：%s" % result["compliance"]["violations"])

    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="写入 evaluation/eval_run_result.md")
    args = parser.parse_args()

    cases = dataio.load_eval_cases()
    rows = []
    for case in cases:
        result = guard.answer(case["query"])
        failures = check(case, result)
        rows.append({"case": case, "result": result, "failures": failures})

    passed = sum(1 for r in rows if not r["failures"])
    total = len(rows)

    lines = ["# Mini Eval 执行结果（规则引擎）", "",
             "用例数 %d｜通过 %d｜通过率 %.0f%%" % (total, passed, passed / total * 100), "",
             "| 用例 | 类型 | 意图 | 结果 | 失败项 |", "| --- | --- | --- | --- | --- |"]
    for r in rows:
        lines.append("| %s | %s | %s | %s | %s |"
                     % (r["case"]["id"], r["case"]["type"], r["result"]["intent"],
                        "PASS" if not r["failures"] else "FAIL",
                        "；".join(r["failures"]) or "-"))
    report = "\n".join(lines)

    print(report)
    print("\n通过率：%d/%d = %.0f%%" % (passed, total, passed / total * 100))

    if args.write:
        path = os.path.join(ROOT, "evaluation", "eval_run_result.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(report + "\n")
        print("已写入 %s" % path)

    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
