"""Evaluation of the two retrieval setups (M2).

Two steps:

  uv run scripts/evaluate.py run
      Runs every query of solr/queries.json in both setups (needs Solr running) and saves the
      top 20 of each one to evaluation/runs/. Then builds the judging pool: the union of both
      top 20s for each need, in evaluation/judgments.tsv. Re-running keeps the judgments that
      are already filled in and only adds the new documents.

  uv run scripts/evaluate.py metrics
      Reads the judgments and computes, for each need and setup: P@5, P@10, AP and nDCG@10,
      plus the means (MAP, ...). Writes evaluation/results.md and the precision-recall curves
      (evaluation/figures/*.pdf, vector format for the report). Does not need Solr.

  uv run scripts/evaluate.py        (run + metrics)

  uv run scripts/evaluate.py trec [--trec-eval PATH]
      Exports the judgments and runs in TREC format (evaluation/trec/qrels.txt and
      run_setup_a.txt / run_setup_b.txt) and, if the official trec_eval program is found
      (--trec-eval, $TREC_EVAL or `trec_eval` on the PATH), runs it on them, saves its output
      next to them and compares every metric with the ones computed here. Does not need Solr.
      trec_eval: https://github.com/usnistgov/trec_eval (git clone, then make).

Judging: open evaluation/judgments.tsv (any spreadsheet or the editor), read each article
(url column) and fill `relevance` following the narrative of the need
(docs/deliverables/m2/information_needs.md):
  1 = relevant, 0 = not relevant (binary relevance).
`judge` and `notes` are optional. Documents not judged yet count as not relevant, and the report
says how many. nDCG@10 is computed with binary gains (1 for relevant, 0 otherwise).
"""

import argparse
import csv
import json
import math
import os
import shutil
import subprocess
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUERIES = ROOT / "solr" / "queries.json"
EVAL = ROOT / "evaluation"
RUNS = EVAL / "runs"
JUDGMENTS = EVAL / "judgments.tsv"
RESULTS = EVAL / "results.md"
FIGURES = EVAL / "figures"
TREC = EVAL / "trec"
# trec_eval measures (from `-m all_trec`, as in the course tutorial 06-evaluation) and how they map
# to the metrics computed here
TREC_MEASURES = {"P_5": "P@5", "P_10": "P@10", "map": "AP", "ndcg_cut_10": "nDCG@10",
                 "Rprec": "R-Prec", "recip_rank": "RR", "bpref": "bpref", "11pt_avg": "11pt"}
MAIN_METRICS = ["P@5", "P@10", "AP", "nDCG@10"]
EXTRA_METRICS = ["R-Prec", "RR", "11pt", "bpref"]
METRIC_NAMES = {"AP": "MAP", "RR": "MRR"}  # name of the mean over the needs
LEVELS = [i / 10 for i in range(11)]  # 11 standard recall levels

SOLR = "http://localhost:8983/solr/battles/select"
SETUPS = {"A": "setup_a", "B": "setup_b"}
DEPTH = 20  # results kept per query (and pool depth)
COLUMNS = ["need", "doc_id", "name", "rank_A", "rank_B", "relevance", "judge", "notes", "url"]

# Chart colors: categorical slots 1-2 of the validated default palette (blue, orange)
COLORS = {"A": "#2a78d6", "B": "#eb6834"}
MARKERS = {"A": "o", "B": "s"}
LINESTYLES = {"A": "--", "B": "-"}


def load_queries():
    return json.loads(QUERIES.read_text(encoding="utf-8"))["queries"]


# --------------------------------------------------------------------------- run

def run_queries():
    import requests

    queries = load_queries()
    RUNS.mkdir(parents=True, exist_ok=True)
    runs = {}
    for label, setup in SETUPS.items():
        run = {}
        for q in queries:
            params = {"q": q["q"], "useParams": setup, "rows": DEPTH, "fl": "id,name,score,wikipedia_url"}
            try:
                r = requests.get(SOLR, params=params, timeout=30)
            except requests.ConnectionError:
                raise SystemExit("Solr is not reachable. Start it with ./startup.sh")
            r.raise_for_status()
            resp = r.json()["response"]
            run[str(q["id"])] = {
                "q": q["q"],
                "num_found": resp["numFound"],
                "results": [{"rank": i + 1, "id": d["id"], "name": d["name"], "score": d["score"],
                             "url": d.get("wikipedia_url", "")} for i, d in enumerate(resp["docs"])],
            }
        (RUNS / f"{setup}.json").write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
        runs[label] = run
        print(f"Saved {RUNS.relative_to(ROOT)}/{setup}.json ({len(run)} queries, top {DEPTH})")
    update_pool(queries, runs)


def read_judgments():
    if not JUDGMENTS.exists():
        return {}
    with open(JUDGMENTS, encoding="utf-8", newline="") as f:
        return {(row["need"], row["doc_id"]): row for row in csv.DictReader(f, delimiter="\t")}


def update_pool(queries, runs):
    rows = read_judgments()
    for q in queries:
        need = str(q["id"])
        for row in rows.values():  # ranks are refreshed below
            if row["need"] == need:
                row["rank_A"] = row["rank_B"] = ""
        for label, run in runs.items():
            for d in run[need]["results"]:
                row = rows.setdefault((need, d["id"]), {c: "" for c in COLUMNS} | {"need": need, "doc_id": d["id"]})
                row["name"], row["url"], row[f"rank_{label}"] = d["name"], d["url"], str(d["rank"])

    def best_rank(row):
        ranks = [int(row[f"rank_{s}"]) for s in SETUPS if row[f"rank_{s}"]]
        return min(ranks) if ranks else DEPTH + 1

    ordered = sorted(rows.values(), key=lambda r: (int(r["need"]), best_rank(r), r["name"]))
    with open(JUDGMENTS, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, delimiter="\t")
        writer.writeheader()
        writer.writerows(ordered)
    judged = sum(1 for r in ordered if r["relevance"].strip())
    print(f"Pool: {len(ordered)} documents in {JUDGMENTS.relative_to(ROOT)} ({judged} judged)")


# ----------------------------------------------------------------------- metrics

def grades_for(judgments, need):
    """doc_id -> relevance (0/1) for the judged documents of one need."""
    out = {}
    for (n, doc), row in judgments.items():
        value = row["relevance"].strip()
        if n == need and value:
            if value not in ("0", "1"):
                raise SystemExit(f"judgments.tsv: need {n}, {row['name']}: relevance must be 0 or 1, got {value!r}")
            out[doc] = int(value)
    return out


def precision_at(ranked, grades, k):
    return sum(1 for d in ranked[:k] if grades.get(d, 0) >= 1) / k


def average_precision(ranked, grades):
    """AP over the ranked list; R = number of relevant documents judged in the pool."""
    total_relevant = sum(1 for g in grades.values() if g >= 1)
    if total_relevant == 0:
        return None
    hits, score = 0, 0.0
    for i, d in enumerate(ranked, start=1):
        if grades.get(d, 0) >= 1:
            hits += 1
            score += hits / i
    return score / total_relevant


def ndcg_at(ranked, grades, k):
    def dcg(gains):
        return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(gains))
    ideal = dcg(sorted(grades.values(), reverse=True)[:k])
    if ideal == 0:
        return None
    return dcg([grades.get(d, 0) for d in ranked[:k]]) / ideal


def interpolated_pr(ranked, grades, levels):
    """11-point interpolated precision, as trec_eval computes it (iprec_at_recall / 11pt_avg).

    Interpolated precision at a recall level = the highest precision at any rank where at least
    that many relevant documents have been retrieved. Like trec_eval, each level is first turned
    into a number of relevant documents by rounding (level * R, halves rounded up), e.g. with
    R = 8, recall 0.9 means 7 relevant documents (7.2 rounded), not 0.9 exactly."""
    total_relevant = sum(1 for g in grades.values() if g >= 1)
    if total_relevant == 0:
        return None
    points, hits = [], 0  # (relevant retrieved so far, precision) at each relevant document
    for i, d in enumerate(ranked, start=1):
        if grades.get(d, 0) >= 1:
            hits += 1
            points.append((hits, hits / i))
    cutoffs = [math.floor(level * total_relevant + 0.5) for level in levels]
    return [max((p for h, p in points if h >= c), default=0.0) for c in cutoffs]


def r_precision(ranked, grades):
    """Precision at R, R = number of relevant documents judged for the need."""
    total_relevant = sum(1 for g in grades.values() if g >= 1)
    return precision_at(ranked, grades, total_relevant) if total_relevant else None


def reciprocal_rank(ranked, grades):
    """1 / rank of the first relevant document (0 if none is retrieved)."""
    if not any(g >= 1 for g in grades.values()):
        return None
    return next((1 / i for i, d in enumerate(ranked, start=1) if grades.get(d, 0) >= 1), 0.0)


def bpref(ranked, grades):
    """Binary preference (trec_eval's definition). Uses only judged documents: an unjudged document
    in the ranking neither helps nor hurts, so it is fairer than AP when judgments are incomplete."""
    total_relevant = sum(1 for g in grades.values() if g >= 1)
    total_nonrelevant = sum(1 for g in grades.values() if g == 0)
    if total_relevant == 0:
        return None
    nonrel_above, score = 0, 0.0
    for d in ranked:
        if d not in grades:
            continue
        if grades[d] >= 1:
            score += 1 - min(nonrel_above, total_relevant) / min(total_relevant, total_nonrelevant) if nonrel_above else 1
        else:
            nonrel_above += 1
    return score / total_relevant


def measures(ranked, grades):
    """Every metric for one ranked list: {metric: value} (None when the need has no judgments)."""
    curve = interpolated_pr(ranked, grades, LEVELS)
    return {"P@5": precision_at(ranked, grades, 5) if grades else None,
            "P@10": precision_at(ranked, grades, 10) if grades else None,
            "AP": average_precision(ranked, grades), "nDCG@10": ndcg_at(ranked, grades, 10),
            "R-Prec": r_precision(ranked, grades), "RR": reciprocal_rank(ranked, grades),
            "11pt": sum(curve) / len(curve) if curve else None, "bpref": bpref(ranked, grades)}


def fmt(x):
    return "n/a" if x is None else f"{x:.2f}"


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def compute_metrics():
    queries = load_queries()
    runs = {}
    for label, setup in SETUPS.items():
        path = RUNS / f"{setup}.json"
        if not path.exists():
            raise SystemExit(f"{path.relative_to(ROOT)} not found: run `uv run scripts/evaluate.py run` first")
        runs[label] = json.loads(path.read_text(encoding="utf-8"))
    judgments = read_judgments()
    levels = LEVELS
    metrics = MAIN_METRICS + EXTRA_METRICS

    per_need, curves = [], {label: {} for label in SETUPS}
    for q in queries:
        need = str(q["id"])
        grades = grades_for(judgments, need)
        pool = [k for k in judgments if k[0] == need]
        row = {"need": need, "title": q["title"], "judged": len(grades), "pool": len(pool),
               "relevant": sum(1 for g in grades.values() if g >= 1)}
        for label in SETUPS:
            if need not in runs[label]:  # query added after the last `run`
                row[label] = {m: None for m in metrics} | {"unjudged@10": "not run"}
                curves[label][need] = None
                continue
            ranked = [d["id"] for d in runs[label][need]["results"]]
            row[label] = measures(ranked, grades) | {"unjudged@10": sum(1 for d in ranked[:10] if d not in grades)}
            curves[label][need] = interpolated_pr(ranked, grades, levels)
        per_need.append(row)

    means = {label: {m: mean([r[label][m] for r in per_need]) for m in metrics} for label in SETUPS}
    write_results(per_need, means, metrics)
    plot_curves(curves, levels, queries)

    judged, pool = sum(r["judged"] for r in per_need), sum(r["pool"] for r in per_need)
    not_run = [r["need"] for r in per_need if any(r[label]["unjudged@10"] == "not run" for label in SETUPS)]
    if not_run:
        print(f"Needs without results yet: {', '.join(not_run)} -> start Solr and run `uv run scripts/evaluate.py run`")
    print(f"Judged {judged}/{pool} pooled documents")
    for label in SETUPS:
        print(f"  Setup {label}: MAP {fmt(means[label]['AP'])}, mean P@10 {fmt(means[label]['P@10'])}, "
              f"mean nDCG@10 {fmt(means[label]['nDCG@10'])}")
    print(f"Wrote {RESULTS} and {FIGURES}/")


def write_results(per_need, means, metrics):
    lines = ["# Evaluation results (M2)", "",
             "Generated by `scripts/evaluate.py metrics` from `evaluation/judgments.tsv`. "
             f"Pool: top {DEPTH} of each setup. Binary relevance (1 = relevant, 0 = not relevant); nDCG@10 uses binary gains.",
             "", "## Judging progress", "",
             "| Need | Title | Judged | Relevant | Unjudged in top 10 (A / B) |", "|---|---|---|---|---|"]
    for r in per_need:
        lines.append(f"| {r['need']} | {r['title']} | {r['judged']}/{r['pool']} | {r['relevant']} | "
                     f"{r['A']['unjudged@10']} / {r['B']['unjudged@10']} |")
    for title, group in (("Per need", MAIN_METRICS), ("Per need, other trec_eval measures", EXTRA_METRICS)):
        lines += ["", f"## {title}", "",
                  "| Need | " + " | ".join(f"{m} A | {m} B" for m in group) + " |",
                  "|---|" + "---|" * (2 * len(group))]
        for r in per_need:
            lines.append(f"| {r['need']} | " + " | ".join(f"{fmt(r['A'][m])} | {fmt(r['B'][m])}" for m in group) + " |")
    lines += ["", "## Means", "", "| Setup | " + " | ".join(
        METRIC_NAMES.get(m, f"mean {m}") for m in metrics) + " |", "|---|" + "---|" * len(metrics)]
    for label in SETUPS:
        lines.append(f"| {label} | " + " | ".join(fmt(means[label][m]) for m in metrics) + " |")
    lines += ["", "R-Prec: precision at R (R = relevant documents judged for the need). RR: reciprocal rank "
              "of the first relevant document (mean: MRR). 11pt: mean of the 11-point interpolated precision "
              "(area under the precision-recall curve). bpref: binary preference, uses only judged documents.",
              "", "Figures: `evaluation/figures/pr_mean.pdf` (11-point interpolated precision-recall, "
              "mean over the judged needs) and `evaluation/figures/pr_per_need.pdf`.", ""]
    RESULTS.write_text("\n".join(lines), encoding="utf-8")


def style_axes(ax):
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.05)
    ax.grid(True, color="#e4e3df", linewidth=0.6)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#8a8984")
    ax.tick_params(colors="#55544f", labelsize=8)


def plot_curves(curves, levels, queries):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIGURES.mkdir(parents=True, exist_ok=True)

    def draw(ax, label, values, marker_size):
        ax.plot(levels, values, color=COLORS[label], linestyle=LINESTYLES[label], linewidth=2,
                marker=MARKERS[label], markersize=marker_size, markeredgecolor="white",
                markeredgewidth=1, label=f"Setup {label}")

    # Mean curve over the needs that have judgments
    fig, ax = plt.subplots(figsize=(4.2, 3.2))
    drawn = False
    for label in SETUPS:
        judged = [c for c in curves[label].values() if c is not None]
        if judged:
            draw(ax, label, [sum(c[i] for c in judged) / len(judged) for i in range(len(levels))], 6)
            drawn = True
    style_axes(ax)
    ax.set_xlabel("Recall", fontsize=9)
    ax.set_ylabel("Interpolated precision", fontsize=9)
    ax.set_title("Precision-recall, mean over needs", fontsize=10, loc="left")
    if drawn:
        ax.legend(frameon=False, fontsize=8)
    else:
        ax.text(0.5, 0.5, "no judgments yet", ha="center", va="center", color="#8a8984", transform=ax.transAxes)
    fig.tight_layout()
    fig.savefig(FIGURES / "pr_mean.pdf")
    plt.close(fig)

    # Small multiples: one panel per need, same scales
    cols = 5
    rows = math.ceil(len(queries) / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(10, 2.5 * rows), sharex=True, sharey=True)
    for ax, q in zip(axes.flat, queries):
        need = str(q["id"])
        for label in SETUPS:
            if curves[label][need] is not None:
                draw(ax, label, curves[label][need], 4)
        style_axes(ax)
        ax.set_title(textwrap.fill(f"{need}. {q['title']}", 28), fontsize=7.5, loc="left")
    for ax in list(axes.flat)[len(queries):]:
        ax.set_visible(False)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    if handles:
        fig.legend(handles, labels, loc="upper center", frameon=False, fontsize=8, ncol=2)
    fig.supxlabel("Recall", fontsize=9)
    fig.supylabel("Interpolated precision", fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIGURES / "pr_per_need.pdf")
    plt.close(fig)


# -------------------------------------------------------------------- trec_eval

def load_runs():
    runs = {}
    for label, setup in SETUPS.items():
        path = RUNS / f"{setup}.json"
        if not path.exists():
            raise SystemExit(f"{path.relative_to(ROOT)} not found: run `uv run scripts/evaluate.py run` first")
        runs[label] = json.loads(path.read_text(encoding="utf-8"))
    return runs


def export_trec(queries, runs, judgments):
    """Write qrels.txt and one run file per setup, in the formats trec_eval reads."""
    TREC.mkdir(parents=True, exist_ok=True)
    needs = [str(q["id"]) for q in queries]

    # qrels: <need> 0 <doc_id> <relevance>, judged documents only
    qrels = [f"{need} 0 {doc} {rel}" for need in needs
             for doc, rel in sorted(grades_for(judgments, need).items())]
    (TREC / "qrels.txt").write_text("\n".join(qrels) + "\n", encoding="utf-8")

    # run: <need> Q0 <doc_id> <rank> <score> <run_name>. trec_eval orders by score (ties broken by
    # doc id), not by rank, so the score written is DEPTH + 1 - rank: same order as Solr returned.
    for label, setup in SETUPS.items():
        lines = [f"{need} Q0 {d['id']} {d['rank']} {DEPTH + 1 - d['rank']} {setup}"
                 for need in needs if need in runs[label] for d in runs[label][need]["results"]]
        (TREC / f"run_{setup}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {TREC.relative_to(ROOT)}/qrels.txt ({len(qrels)} judgments) and "
          f"{', '.join(f'run_{s}.txt' for s in SETUPS.values())}")


def find_trec_eval(path):
    for candidate in (path, os.environ.get("TREC_EVAL"), shutil.which("trec_eval")):
        if candidate and Path(candidate).is_file():
            return str(Path(candidate).resolve())
    return None


def run_trec_eval(binary, setup):
    """Run trec_eval on one setup; returns {need or 'all': {measure: value}}."""
    # all_trec: every standard measure (as in the course tutorial); the full output is saved and the
    # measures in TREC_MEASURES are compared with ours
    cmd = [binary, "-q", "-m", "all_trec", str(TREC / "qrels.txt"), str(TREC / f"run_{setup}.txt")]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    (TREC / f"trec_eval_{setup}.txt").write_text(out, encoding="utf-8")
    values = {}
    for line in out.splitlines():
        measure, need, value = line.split()
        if measure in TREC_MEASURES:
            values.setdefault(need, {})[TREC_MEASURES[measure]] = float(value)
    return values


def ours(queries, runs, judgments):
    """The same metrics computed by this script: {setup label: {need: {metric: value}}}."""
    out = {label: {} for label in SETUPS}
    for q in queries:
        need = str(q["id"])
        grades = grades_for(judgments, need)
        if not grades or sum(grades.values()) == 0:
            continue  # trec_eval only evaluates needs with relevant documents in the qrels
        for label in SETUPS:
            if need not in runs[label]:
                continue
            out[label][need] = measures([d["id"] for d in runs[label][need]["results"]], grades)
    return out


def trec_step(trec_eval_path):
    queries, runs, judgments = load_queries(), load_runs(), read_judgments()
    export_trec(queries, runs, judgments)
    binary = find_trec_eval(trec_eval_path)
    if not binary:
        print("trec_eval not found (use --trec-eval PATH or set $TREC_EVAL). The files above can be "
              "evaluated with:\n  trec_eval -q -m all_trec evaluation/trec/qrels.txt "
              "evaluation/trec/run_setup_a.txt")
        return

    mine = ours(queries, runs, judgments)
    worst = 0.0
    print(f"\ntrec_eval ({binary}) vs evaluate.py, per need:")
    print(f"  {'setup':5} {'need':>4} " + " ".join(f"{m:>16}" for m in TREC_MEASURES.values()))
    for label, setup in SETUPS.items():
        theirs = run_trec_eval(binary, setup)
        for need in sorted((n for n in theirs if n != "all"), key=int):
            cells = []
            for m in TREC_MEASURES.values():
                t, o = theirs[need][m], mine[label].get(need, {}).get(m)
                diff = abs(t - o) if o is not None else float("inf")
                worst = max(worst, diff)
                cells.append(f"{t:.4f} / {o:.4f}" if o is not None else f"{t:.4f} / n/a")
            print(f"  {label:5} {need:>4} " + " ".join(f"{c:>16}" for c in cells))
        if "all" in theirs:
            print(f"  {label:5} {'all':>4} " + " ".join(f"{theirs['all'][m]:>16.4f}" for m in TREC_MEASURES.values())
                  + "   (trec_eval mean)")
    print(f"\nLargest difference: {worst:.6f} -> " + ("same results." if worst < 1e-4 else "CHECK: results differ."))
    print(f"trec_eval output saved in {TREC.relative_to(ROOT)}/trec_eval_<setup>.txt")


# -------------------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", nargs="?", choices=["run", "metrics", "trec"], help="default: run + metrics")
    parser.add_argument("--trec-eval", help="path to the trec_eval program (for the trec step)")
    args = parser.parse_args()
    if args.step in (None, "run"):
        run_queries()
    if args.step in (None, "metrics"):
        compute_metrics()
    if args.step == "trec":
        trec_step(args.trec_eval)


if __name__ == "__main__":
    main()
