"""Offline retrieval evaluation and paired human-response timing analysis.

No emails are fetched/sent and no LLM requests are made. Run from any directory.
"""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import statistics
import sys
import tempfile
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]

# Fixed, synthetic support prompts; labels refer to the default knowledge base.
CASES = [
    ("forgot password login", "Account Access Issues"),
    ("account email access problem", "Account Access Issues"),
    ("locked out of my profile", "Account Access Issues"),
    ("reset password", "Account Access Issues"),
    ("billing invoice charges", "Billing Questions"),
    ("update payment methods", "Billing Questions"),
    ("recent transactions dashboard", "Billing Questions"),
    ("charged twice", "Billing Questions"),
    ("technical error browser", "Technical Support"),
    ("bug reproduce issue", "Technical Support"),
    ("application crashes on launch", "Technical Support"),
    ("steps to reproduce", "Technical Support"),
    ("feature request improvement", "Feature Requests"),
    ("product suggestion", "Feature Requests"),
    ("please add dark mode", "Feature Requests"),
    ("new feature requirements", "Feature Requests"),
    ("refund policy money", "Refund Policy"),
    ("refund order number", "Refund Policy"),
    ("eligible refund business days", "Refund Policy"),
    ("want my money back", "Refund Policy"),
    ("astronomy telescope galaxies", None),
    ("football tournament scores", None),
    ("vegetable soup recipe", None),
    ("train station timetable", None),
]

def summarize_rankings(rows):
    known = [r for r in rows if r["expected"] is not None]
    other = [r for r in rows if r["expected"] is None]
    if not known:
        raise ValueError("At least one labeled in-domain query is required")
    ranks = [r["rank"] for r in known]
    positive_ranks = [r.get("positive_rank", r["rank"]) for r in known]
    return {
        "labeled_queries": len(known),
        "out_of_domain_queries": len(other),
        "hit_at_1": sum(r == 1 for r in ranks) / len(known),
        "hit_at_3": sum(r is not None and r <= 3 for r in ranks) / len(known),
        "mrr_at_3": sum(1 / r for r in ranks if r is not None and r <= 3) / len(known),
        "positive_score_hit_at_1": sum(r == 1 for r in positive_ranks) / len(known),
        "positive_score_hit_at_3": sum(r is not None and r <= 3 for r in positive_ranks) / len(known),
        "positive_score_mrr_at_3": sum(1 / r for r in positive_ranks if r is not None and r <= 3) / len(known),
        "out_of_domain_nonempty_rate": (
            sum(bool(r["retrieved"]) for r in other) / len(other) if other else None
        ),
        "out_of_domain_positive_score_rate": (
            sum(r["top_score"] > 0 for r in other) / len(other) if other else None
        ),
    }

def evaluate_retrieval():
    # Use the existing fallback retrieval implementation and its default FAQ.
    # The working directory and SQLite database are disposable.
    sys.path.insert(0, str(ROOT / "backend"))
    from rag_service_simple import SimpleRAGService
    old_cwd = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            os.chdir(tmp)
            service = SimpleRAGService()
            rows = []
            timings = []
            for query, expected in CASES:
                start = perf_counter()
                retrieved = service.retrieve_relevant_knowledge(query, top_k=3)
                timings.append((perf_counter() - start) * 1000)
                titles = [r["title"] for r in retrieved]
                rank = titles.index(expected) + 1 if expected in titles else None
                rows.append({"query": query, "expected": expected, "rank": rank,
                             "positive_rank": rank if rank and retrieved[rank - 1]["similarity"] > 0 else None,
                             "retrieved": titles,
                             "top_score": float(retrieved[0]["similarity"]) if retrieved else 0.0})
            result = summarize_rankings(rows)
            result.update({"knowledge_documents": service.get_document_count(),
                           "retrieval_latency_median_ms": statistics.median(timings),
                           "implementation": "SimpleRAGService keyword fallback",
                           "rows": rows})
            return result
        finally:
            os.chdir(old_cwd)

def evaluate_timing(path):
    """Compare matched, quality-reviewed manual and assisted response workflows."""
    with Path(path).open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        raise ValueError("No real paired measurements provided")
    seen = set()
    paired = []
    for row in rows:
        ident = row["case_id"].strip()
        if not ident or ident in seen:
            raise ValueError("case_id must be nonempty and unique")
        seen.add(ident)
        m, a = float(row["manual_seconds"]), float(row["assisted_seconds"])
        if not (math.isfinite(m) and math.isfinite(a) and m > 0 and a > 0):
            raise ValueError("Both measured times must be finite and positive")
        quality = [row[k].strip().lower() for k in ("manual_pass", "assisted_pass")]
        if any(q not in {"true", "false"} for q in quality):
            raise ValueError("Quality flags must be true or false")
        paired.append((m, a, quality[0] == "true", quality[1] == "true"))
    good = [(m, a) for m, a, mp, ap in paired if mp and ap]
    result = {
        "all_pairs": len(paired),
        "both_quality_pass": len(good),
        "manual_quality_pass_rate": sum(p[2] for p in paired) / len(paired),
        "assisted_quality_pass_rate": sum(p[3] for p in paired) / len(paired),
        "mean_manual_seconds": None,
        "mean_assisted_seconds": None,
        "time_reduction_percent_on_both_pass": None,
    }
    if good:
        m, a = (statistics.mean(v) for v in zip(*good))
        result.update(mean_manual_seconds=m, mean_assisted_seconds=a,
                      time_reduction_percent_on_both_pass=100 * (m - a) / m)
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["retrieval", "timing"])
    parser.add_argument("--csv", type=Path, help="Actual paired timing records")
    parser.add_argument("--out", type=Path, help="Optional JSON result file")
    args = parser.parse_args()
    if args.mode == "timing" and args.csv is None:
        parser.error("timing mode requires --csv")
    result = evaluate_retrieval() if args.mode == "retrieval" else evaluate_timing(args.csv)
    output = json.dumps(result, indent=2, allow_nan=False)
    if args.out:
        args.out.write_text(output + "\n", encoding="utf-8")
    print(output)

if __name__ == "__main__":
    main()
