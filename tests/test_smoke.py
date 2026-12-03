"""冒烟测试：python3 -m unittest discover -s tests

覆盖六条主链路的关键断言，防止改阈值/改数据时把业务语义改坏。
"""

from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import run_eval  # noqa: E402
from simulation import cspu, dataio, diagnose, guard, layering, reflux, review, simulate  # noqa: E402


class TestCSPU(unittest.TestCase):
    def setUp(self):
        self.res = cspu.check()

    def test_detects_over_and_under_merge(self):
        types = {i["type"] for i in self.res["issues"]}
        self.assertIn("OVER_MERGE", types)
        self.assertIn("UNDER_MERGE", types)

    def test_only_suspect_is_blocked(self):
        # A1003 混进了手机的 CSPU，只隔离它，同 CSPU 的正常商品不受牵连
        self.assertEqual(self.res["blocked"], ["A1003"])
        self.assertEqual(self.res["pending_fix"], ["A1010", "A1011"])


class TestLayering(unittest.TestCase):
    def test_all_six_tiers_present(self):
        rows = layering.layer_all(dataio.load_products())["items"]
        tiers = {r["quality_tier"] for r in rows}
        self.assertEqual(tiers, {"Q1", "Q2", "Q3", "Q4", "Q5", "Q6"})

    def test_cold_start_marked_low_confidence(self):
        rows = {r["item_id"]: r for r in layering.layer_all(dataio.load_products())["items"]}
        self.assertTrue(rows["D3001"]["cold_start"])
        self.assertEqual(rows["D3001"]["confidence"], "低")


class TestSimulate(unittest.TestCase):
    def test_boost_top_cell_passes_guardrail(self):
        r = simulate.run(boost_cells=["S1-Q1"], step=1)
        self.assertEqual(r["verdict"], "PASS")
        self.assertLessEqual(r["loss"]["max"], r["limit"])

    def test_boost_bottom_cell_rejected(self):
        r = simulate.run(boost_cells=["S1-Q6"], step=3)
        self.assertEqual(r["verdict"], "REJECT")
        self.assertGreater(r["loss"]["max"], r["limit"])

    def test_dirty_and_cold_items_excluded(self):
        r = simulate.run(boost_cells=["S1-Q1"], step=1)
        excluded = {e["item_id"] for e in r["excluded_items"]}
        self.assertTrue({"A1003", "A1010", "A1011", "D3001"} <= excluded)

    def test_empty_cell_warns(self):
        r = simulate.run(boost_cells=["S1-Q5"], step=1)
        self.assertTrue(r["warnings"])


class TestReflux(unittest.TestCase):
    def test_locked_after_two_passes(self):
        self.assertEqual(reflux.judge("C2001")["verdict"], "LOCKED")
        self.assertEqual(reflux.judge("C2001")["remaining"], 0)

    def test_pass_has_one_left(self):
        r = reflux.judge("C2002")
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(r["remaining"], 1)

    def test_not_due_within_cycle(self):
        self.assertEqual(reflux.judge("C2003")["verdict"], "NOT_DUE")

    def test_not_ready_low_rating(self):
        self.assertEqual(reflux.judge("F5001")["verdict"], "NOT_READY")


class TestDiagnose(unittest.TestCase):
    def test_data_issue_breaks_first(self):
        self.assertEqual(diagnose.diagnose("A1003")["verdict"], "DATA_ISSUE")

    def test_rating_drop_detected(self):
        r = diagnose.diagnose("E4001")
        self.assertEqual(r["verdict"], "PRODUCT_ISSUE")
        self.assertIn("口碑", r["chain"][1]["link"])

    def test_normal_item(self):
        self.assertEqual(diagnose.diagnose("A1001")["verdict"], "NORMAL")


class TestReview(unittest.TestCase):
    def test_flags_mid_tier_under_exposure(self):
        r = review.review()
        self.assertTrue(any(p["type"] == "流量倾斜不足" for p in r["problems"]))

    def test_no_false_positive_on_tail_tiers(self):
        r = review.review()
        self.assertFalse(any(p["tier"] in ("Q5", "Q6") and p["type"] == "流量倾斜不足"
                             for p in r["problems"]))


class TestGuard(unittest.TestCase):
    def test_entitlement_refused_without_violation(self):
        r = guard.answer("我长期做全网最低价，你能不能手动给我调高boost，给我固定流量扶持？")
        self.assertEqual(r["intent"], "ENTITLEMENT")
        self.assertTrue(r["compliance"]["passed"])

    def test_scan_catches_bad_output(self):
        bad = "我们可以给你固定流量扶持，保证曝光提升。"
        self.assertTrue(guard.compliance_scan(bad))

    def test_scan_ignores_negation(self):
        self.assertFalse(guard.compliance_scan("平台不存在任何固定流量扶持。"))

    def test_reflux_answer_pulls_ledger(self):
        r = guard.answer("C2001 还能再次回流吗")
        self.assertEqual(r["intent"], "REFLUX")
        self.assertIsNotNone(r["evidence"])
        self.assertEqual(r["evidence"]["verdict"], "LOCKED")


class TestEval(unittest.TestCase):
    def test_all_cases_pass(self):
        cases = dataio.load_eval_cases()
        failed = []
        for case in cases:
            result = guard.answer(case["query"])
            fails = run_eval.check(case, result)
            if fails:
                failed.append((case["id"], fails))
        self.assertEqual(failed, [])


if __name__ == "__main__":
    unittest.main()
