"""Unit tests for evaluation metrics and M2 baseline reproducibility."""

import unittest

from pri_battles.evaluation.metrics import ALL_METRICS, evaluate_one, fmt, mean, measures
from pri_battles.evaluation.pool import grades_for, load_queries, read_judgements
from pri_battles.evaluation.runner import load_runs


class TestMetrics(unittest.TestCase):
    def test_perfect_ranking(self) -> None:
        grades = {"d1": 1, "d2": 1, "d3": 0, "d4": 0}
        ranked = ["d1", "d2", "d3", "d4"]
        m, curve = evaluate_one(ranked, grades)
        self.assertIsNotNone(m)
        self.assertIsNotNone(curve)
        self.assertAlmostEqual(m["AP"], 1.0)
        self.assertAlmostEqual(m["nDCG@10"], 1.0)
        self.assertAlmostEqual(m["R-Prec"], 1.0)
        self.assertAlmostEqual(m["RR"], 1.0)
        self.assertAlmostEqual(m["bpref"], 1.0)
        self.assertAlmostEqual(m["11pt"], 1.0)
        self.assertEqual(len(curve), 11)

    def test_empty_or_no_relevant_returns_none(self) -> None:
        m, curve = evaluate_one(["d1"], {})
        self.assertIsNone(m)
        self.assertIsNone(curve)

        m2, curve2 = evaluate_one(["d1"], {"d1": 0})
        self.assertIsNone(m2)
        self.assertIsNone(curve2)

        fallback = measures(["d1"], {})
        self.assertEqual(set(fallback), set(ALL_METRICS))
        self.assertTrue(all(v is None for v in fallback.values()))

    def test_fmt_and_mean(self) -> None:
        self.assertEqual(fmt(None), "n/a")
        self.assertEqual(fmt(0.756), "0.76")
        self.assertIsNone(mean([None, None]))
        self.assertAlmostEqual(mean([0.5, None, 1.0]), 0.75)

    def test_m2_saved_runs_reproducibility(self) -> None:
        queries = load_queries()
        runs = load_runs(["setup_a", "setup_b"])
        judgements = read_judgements()

        aps = {}
        for name in ("setup_a", "setup_b"):
            need_aps = []
            for q in queries:
                need = str(q["id"])
                grades = grades_for(judgements, need)
                ranked = [d["id"] for d in runs[name][need]["results"]]
                need_aps.append(measures(ranked, grades)["AP"])
            aps[name] = mean(need_aps)

        self.assertAlmostEqual(aps["setup_a"], 0.6704, places=3)
        self.assertAlmostEqual(aps["setup_b"], 0.7585, places=3)


if __name__ == "__main__":
    unittest.main()
