import pytrec_eval

TREC_MEASURES = {
    "P_5": "P@5",
    "P_10": "P@10",
    "map": "AP",
    "ndcg_cut_10": "nDCG@10",
    "Rprec": "R-Prec",
    "recip_rank": "RR",
    "bpref": "bpref",
    "11pt_avg": "11pt"
}
PYTREC_MEASURES = set(TREC_MEASURES) | {"iprec_at_recall"}

MAIN_METRICS = ["P@5", "P@10", "AP", "nDCG@10"]
EXTRA_METRICS = ["R-Prec", "RR", "11pt", "bpref"]
ALL_METRICS = MAIN_METRICS + EXTRA_METRICS
METRIC_NAMES = {"AP": "MAP", "RR": "MRR"}  # name of the mean over the needs
LEVELS = [i / 10 for i in range(11)]  # 11 standard recall levels

def evaluate_one(ranked: list[str], grades: dict[str, int]):
    """Evaluate one ranked list with pytrec_eval -> ({metric: value}, 11-pt curve)."""

    if not grades or not any(g >= 1 for g in grades.values()):
        return None, None

    run = {}
    for i, doc_id in enumerate(ranked):
        run.setdefault(doc_id, float(len(ranked) - i))

    evaluator = pytrec_eval.RelevanceEvaluator(
        {"q": grades},
        PYTREC_MEASURES
    )
    res = evaluator.evaluate({"q": run}).get("q")

    if not res:
        return None, None

    metric_values = {label: res[trec_key] for trec_key, label in TREC_MEASURES.items()}
    curve = [res[f"iprec_at_recall_{lvl:.2f}"] for lvl in LEVELS]

    return metric_values, curve

def measures(ranked: list[str], grades: dict[str, int]) -> dict[str, float | None]:
    """Every metric for one ranked list: {metric: value} (None when the need has no relevant docs judged)."""
    m, _ = evaluate_one(ranked, grades)

    return m if m is not None else {k: None for k in MAIN_METRICS + EXTRA_METRICS}

def fmt(x):
    return "n/a" if x is None else f"{x:.2f}"

def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None
