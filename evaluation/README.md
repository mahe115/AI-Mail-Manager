# Resume metric verification

The earlier 70% response-time reduction is a claim, not established by the repository's README or response analytics alone. Do not describe it as measured without paired records. The 1,000+ monthly emails figure is a design target, not demonstrated throughput.

## Offline retrieval experiment (2027-01-01)

Run with Python 3.9+ and the existing configuration dependency python-dotenv:

    python evaluation/resume_metrics.py retrieval --out retrieval_results.json
    python -m unittest discover -s evaluation -v

The evaluator calls the actual SimpleRAGService keyword fallback using five default FAQ documents and an isolated SQLite database. The fixed suite has 20 labeled synthetic, in-domain support queries (four per topic) and four off-topic queries. There is no GPT call, Gmail access, model training, or simulated response timing. It is a small diagnostic suite, not an independent production benchmark.

Observed result:
- Raw Hit@1: 17/20 (85%); raw Hit@3: 19/20 (95%); raw MRR@3: 0.8917.
- Requiring a positive similarity for the expected document: Hit@1 and Hit@3 both 16/20 (80%); MRR@3 0.80.
- All four off-topic prompts returned documents, despite all four top scores being zero. Therefore raw rank measures can overstate quality: zero-score documents are still returned by the service. Failure examples include "charged twice" and "please add dark mode".
- Three evaluation regression tests passed. Local latency is included in the result but is environment-specific.

Use the positive-score result for interview discussion, and report the limitations: this is the keyword fallback, not semantic vector retrieval, not end-to-end generation, and not a production dataset.

## Measure real response-time improvement

Copy timing_template.csv. Use representative synthetic or authorized de-identified emails and a fixed response-quality rubric (accuracy, completeness, policy compliance). Time each case with manual drafting and AI-assisted drafting including reading the email, retrieval, generation, human edits and approval. Keep sending and waiting for a customer reply out of both timings. Use the same task, randomize/counterbalance order, account for learning, and record pass/fail for both drafts. Keep credentials and real emails out of Git.

    python evaluation/resume_metrics.py timing --csv /path/to/actual_timings.csv

The script reports quality pass rates, number of paired cases passing both, average times for those pairs, and percentage time reduction = 100 * (manual mean - assisted mean) / manual mean. Report quality failures alongside the time reduction, and give sample size and benchmark context. An empty file is rejected. The 70% used in a unit test is arithmetic only, not evidence of a real result. Do not claim a measured result until actual records exist.

The README previously described GPT-4; the current backend/config.py defaults to gpt-3.5-turbo. Specify which configuration/model any later paid evaluation actually uses, rather than assuming GPT-4.
