"""Exploratory data analysis of data/battles.jsonl.

Usage:   uv run scripts/eda.py
Output:  statistics printed to stdout, figures saved in data/figures/
Needs:   matplotlib  (uv add matplotlib)
"""
import json
import re
import statistics
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "battles.jsonl"
FIG_DIR = ROOT / "data" / "figures"

# Small Portuguese stopword list, enough for a "with / without stopwords" comparison
STOPWORDS = set(
    """a o as os um uma uns umas de do da dos das em no na nos nas por para com sem sob sobre entre
    e ou mas que se como mais menos não já também foi foram era eram é são ser ter tinha tinham
    tem teve seu sua seus suas ao aos à às pelo pela pelos pelas este esta estes estas esse essa
    esses essas isso isto ele ela eles elas lhe lhes onde quando até após durante depois ainda
    sua mesmo cada outro outra outros outras num numa""".split()
)
TOKEN = re.compile(r"[^\W\d_]+", re.UNICODE)


def load():
    return [json.loads(line) for line in DATA.read_text(encoding="utf-8").splitlines() if line.strip()]


def tokens(text):
    return TOKEN.findall(text.lower())


def year_of(date):
    """First 3-4 digit number of the date string (works for ISO dates and infobox text)."""
    if not date:
        return None
    m = re.search(r"\b(\d{3,4})\b", date)
    return int(m.group(1)) if m else None


def save(fig, name):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, dpi=200)
    plt.close(fig)


def main():
    docs = load()
    n = len(docs)

    # ---- overview -------------------------------------------------------
    print(f"Documents: {n}")
    print("By country:", dict(Counter("+".join(d["country"]) for d in docs)))

    fields = {
        "date": lambda d: d["date"],
        "location name": lambda d: d["location"]["name"],
        "coordinates": lambda d: d["location"]["coordinates"],
        "commanders": lambda d: d["commanders"],
        "Wikidata id": lambda d: d["battle_id"].startswith("Q"),
    }
    present = {k: sum(bool(f(d)) for d in docs) for k, f in fields.items()}
    print("\nField coverage:")
    for k, v in present.items():
        print(f"  {k:15s} {v:4d} ({100 * v / n:.0f}%)")

    # ---- document length -----------------------------------------------
    lengths = [len(d["unstructured_text"].split()) for d in docs]
    q = statistics.quantiles(lengths, n=4)
    print(f"\nWords per document: mean {statistics.mean(lengths):.0f}, median {statistics.median(lengths):.0f}, "
          f"Q1 {q[0]:.0f}, Q3 {q[2]:.0f}, min {min(lengths)}, max {max(lengths)}")
    for t in (100, 200, 500, 1000, 5000):
        print(f"  documents with < {t:5d} words: {sum(w < t for w in lengths)}")
    print("  shortest:", ", ".join(f"{d['name']} ({w})" for w, d in sorted(zip(lengths, docs), key=lambda x: x[0])[:5]))
    print("  longest: ", ", ".join(f"{d['name']} ({w})" for w, d in sorted(zip(lengths, docs), key=lambda x: -x[0])[:5]))

    fig, ax = plt.subplots(figsize=(5, 3))
    ax.hist(lengths, bins=[10 ** (i / 4) for i in range(4, 21)], color="#4c72b0")
    ax.set_xscale("log")
    ax.set_xlabel("Words per document (log scale)")
    ax.set_ylabel("Documents")
    save(fig, "length_distribution.png")

    # length by country
    for tag in ("PT", "BR"):
        ls = [w for w, d in zip(lengths, docs) if d["country"] == [tag]]
        if ls:
            print(f"  {tag} only: n={len(ls)}, mean {statistics.mean(ls):.0f}, median {statistics.median(ls):.0f}")

    # ---- vocabulary -----------------------------------------------------
    all_tokens = [t for d in docs for t in tokens(d["unstructured_text"])]
    counts = Counter(all_tokens)
    content = Counter({t: c for t, c in counts.items() if t not in STOPWORDS and len(t) > 2})
    print(f"\nTokens: {len(all_tokens)}, vocabulary: {len(counts)}, "
          f"hapax legomena: {sum(c == 1 for c in counts.values())}")
    print("Top 15 terms (all):          ", ", ".join(f"{t} ({c})" for t, c in counts.most_common(15)))
    print("Top 15 terms (no stopwords): ", ", ".join(f"{t} ({c})" for t, c in content.most_common(15)))

    fig, ax = plt.subplots(figsize=(5, 3))
    for c, label in ((counts, "all terms"), (content, "without stopwords")):
        freqs = sorted(c.values(), reverse=True)
        ax.loglog(range(1, len(freqs) + 1), freqs, label=label)
    ax.set_xlabel("Rank")
    ax.set_ylabel("Frequency")
    ax.legend()
    save(fig, "zipf.png")

    # ---- time -----------------------------------------------------------
    years = [y for y in (year_of(d["date"]) for d in docs) if y]
    centuries = Counter((y - 1) // 100 + 1 for y in years)
    print(f"\nBattles with a parsable year: {len(years)} (range {min(years)}-{max(years)})")
    fig, ax = plt.subplots(figsize=(6, 3))
    keys = sorted(centuries)
    ax.bar([str(k) for k in keys], [centuries[k] for k in keys], color="#55a868")
    ax.set_xlabel("Century")
    ax.set_ylabel("Battles")
    save(fig, "battles_by_century.png")

    # ---- missing data and country --------------------------------------
    fig, ax = plt.subplots(figsize=(5, 3))
    ax.barh(list(present), [100 * v / n for v in present.values()], color="#c44e52")
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of documents with the field")
    save(fig, "field_coverage.png")

    fig, ax = plt.subplots(figsize=(4, 3))
    by_country = Counter("+".join(d["country"]) for d in docs)
    ax.bar(list(by_country), list(by_country.values()), color="#8172b2")
    ax.set_ylabel("Documents")
    save(fig, "documents_by_country.png")

    # ---- commanders and locations --------------------------------------
    n_cmd = [len(d["commanders"]) for d in docs]
    print(f"\nCommanders per document: mean {statistics.mean(n_cmd):.1f}, max {max(n_cmd)}")
    print("Most frequent locations:", ", ".join(
        f"{k} ({v})" for k, v in Counter(d["location"]["name"] for d in docs if d["location"]["name"]).most_common(8)))

    print(f"\nFigures saved in {FIG_DIR}")


if __name__ == "__main__":
    main()