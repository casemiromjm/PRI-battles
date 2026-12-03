"""CLI entrypoint for running and evaluating any registered retrievers.

Examples:
  uv run scripts/evaluate.py run                                 # run all registered retrievers
  uv run scripts/evaluate.py run --runs setup_a setup_b          # run specific retrievers
  uv run scripts/evaluate.py metrics                             # evaluate all saved runs
  uv run scripts/evaluate.py metrics --runs setup_b semantic --out evaluation/results_m3.md
  uv run scripts/evaluate.py trec                                # export TREC files + pytrec_eval summary
"""

import argparse
from pathlib import Path

from pri_battles.config import DEFAULT_DEPTH, FIGURES_DIR, RESULTS_PATH
from pri_battles.evaluation import compute_metrics, run_retrievers, trec_step


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", nargs="?", choices=["run", "metrics", "trec"], help="default: run + metrics")
    parser.add_argument("--runs", nargs="+", help="retriever/run names (default: all registered / all saved)")
    parser.add_argument("--depth", type=int, default=DEFAULT_DEPTH, help="top-k results per query")
    parser.add_argument("--out", type=Path, default=RESULTS_PATH, help="markdown report output path")
    parser.add_argument("--figures", type=Path, default=FIGURES_DIR, help="PR curve output directory")
    args = parser.parse_args()

    if args.step in (None, "run"):
        run_retrievers(run_names=args.runs, depth=args.depth)
    if args.step in (None, "metrics"):
        compute_metrics(run_names=args.runs, results_path=args.out, figures_dir=args.figures)
    if args.step == "trec":
        trec_step(run_names=args.runs)


if __name__ == "__main__":
    main()
