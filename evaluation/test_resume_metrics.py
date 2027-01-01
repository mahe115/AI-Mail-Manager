import tempfile
import unittest
from pathlib import Path
from resume_metrics import evaluate_retrieval, evaluate_timing, summarize_rankings

class MetricsTests(unittest.TestCase):
    def test_ranking(self):
        rows = [{"expected":"x","rank":1,"retrieved":["x"],"top_score":1},
                {"expected":"y","rank":2,"retrieved":["x","y"],"top_score":0.5},
                {"expected":"z","rank":None,"retrieved":[],"top_score":0},
                {"expected":None,"rank":None,"retrieved":["x"],"top_score":0}]
        result = summarize_rankings(rows)
        self.assertAlmostEqual(result["hit_at_1"], 1/3)
        self.assertAlmostEqual(result["hit_at_3"], 2/3)
        self.assertAlmostEqual(result["mrr_at_3"], 0.5)
        self.assertEqual(result["out_of_domain_nonempty_rate"], 1)
        self.assertEqual(result["out_of_domain_positive_score_rate"], 0)

    def test_timing_formula_and_quality_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pairs.csv"
            p.write_text("case_id,manual_seconds,assisted_seconds,manual_pass,assisted_pass\na,10,3,true,true\nb,20,6,true,true\nc,20,1,true,false\n")
            result = evaluate_timing(p)
            self.assertEqual(result["both_quality_pass"], 2)
            self.assertAlmostEqual(result["time_reduction_percent_on_both_pass"], 70)
            self.assertAlmostEqual(result["assisted_quality_pass_rate"], 2/3)
            p.write_text("case_id,manual_seconds,assisted_seconds,manual_pass,assisted_pass\na,0,3,true,true\n")
            with self.assertRaises(ValueError):
                evaluate_timing(p)

    def test_existing_retrieval_service(self):
        result = evaluate_retrieval()
        self.assertEqual(result["knowledge_documents"], 5)
        self.assertEqual(result["labeled_queries"], 20)
        self.assertEqual(result["out_of_domain_queries"], 4)
        self.assertLessEqual(result["hit_at_1"], result["hit_at_3"])
        self.assertEqual(len(result["rows"]), 24)

if __name__ == "__main__":
    unittest.main()
