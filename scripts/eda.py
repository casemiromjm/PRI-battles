"""Exploratory data analysis of data/battles.jsonl (+ excluded / locations / commanders .jsonl if present).

Usage:   uv run scripts/eda.py
Output:  statistics printed to stdout, figures saved in data/figures/
Needs:   matplotlib  (uv add matplotlib)
"""
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "battles.jsonl"
EXCLUDED = ROOT / "data" / "excluded.jsonl"
LOCATIONS = ROOT / "data" / "locations.jsonl"
COMMANDERS = ROOT / "data" / "commanders.jsonl"
FIG_DIR = ROOT / "data" / "figures"

# Groups (centuries, countries) with fewer documents get no "distinctive terms"
MIN_GROUP = 10

# Small Portuguese stopword list, enough for a "with / without stopwords" comparison
STOPWORDS = set(
    """a o as os um uma uns umas de do da dos das em no na nos nas por para com sem sob sobre entre
    e ou mas que se como mais menos não já também foi foram era eram é são ser ter tinha tinham
    tem teve seu sua seus suas ao aos à às pelo pela pelos pelas este esta estes estas esse essa
    esses essas isso isto ele ela eles elas lhe lhes onde quando até após durante depois ainda
    sua mesmo cada outro outra outros outras num numa""".split()
)
TOKEN = re.compile(r"[^\W\d_]+", re.UNICODE)


def load(path=DATA):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def tokens(text):
    return TOKEN.findall(text.lower())


def year_of(date):
    """First 3-4 digit number of the date string (works for ISO dates and infobox text)."""
    if not date:
        return None
    m = re.search(r"\b(\d{3,4})\b", date)
    return int(m.group(1)) if m else None


def distinctive_terms(groups, doc_terms, k=8):
    """Most distinctive terms of each group of documents: log-odds ratio of the term's document
    frequency in the group vs the other documents, with an informative Dirichlet prior
    (Monroe et al., 2008). Document frequency rather than term counts, so one very long
    article cannot dominate its group."""
    df = Counter(t for terms in doc_terms.values() for t in terms)
    a0 = sum(df.values())
    out = {}
    for g, ids in groups.items():
        dfg = Counter(t for i in ids for t in doc_terms[i])
        ng = sum(dfg.values())
        no = a0 - ng
        scores = {}
        for t, c in dfg.items():
            if c < 3:  # in fewer than 3 documents of the group
                continue
            a, o = df[t], df[t] - c
            delta = math.log((c + a) / (ng + a0 - c - a)) - math.log((o + a) / (no + a0 - o - a))
            scores[t] = delta / math.sqrt(1 / (c + a) + 1 / (o + a))
        out[g] = sorted(scores, key=scores.get, reverse=True)[:k]
    return out


def save(fig, name, scope):
    """scope: which documents the figure covers, shown as its title."""
    fig.axes[0].set_title(scope, fontsize=9)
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
    ax.hist(lengths, bins=range(0, max(lengths) + 250, 250), color="#4c72b0")
    ax.set_xlabel("Words per document (bins of 250 words)")
    ax.set_ylabel("Documents")
    save(fig, "length_distribution.png", f"All {n} battle documents")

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
    save(fig, "zipf.png", f"All {n} battle documents ({len(all_tokens)} tokens)")

    # ---- document frequency / IDF ---------------------------------------
    doc_terms = {d["battle_id"]: {t for t in tokens(d["unstructured_text"]) if t not in STOPWORDS and len(t) > 2}
                 for d in docs}
    df = Counter(t for terms in doc_terms.values() for t in terms)
    idf = {t: math.log(n / c) for t, c in df.items()}
    print(f"\nDocument frequency (content terms, {len(df)}): "
          f"in 1 document {sum(c == 1 for c in df.values())}, "
          f"in >= 10% {sum(c >= n / 10 for c in df.values())}, in >= 50% {sum(c >= n / 2 for c in df.values())}")
    print("  highest DF (lowest IDF):", ", ".join(f"{t} ({c}, {idf[t]:.2f})" for t, c in df.most_common(12)))
    print(f"  IDF: mean {statistics.mean(idf.values()):.2f}, median {statistics.median(idf.values()):.2f}, "
          f"max {max(idf.values()):.2f} (= log N, terms in a single document)")

    fig, ax = plt.subplots(figsize=(5, 3))
    ax.hist(list(idf.values()), bins=30, color="#4c72b0")
    ax.set_xlabel("IDF = ln(N / document frequency)")
    ax.set_ylabel("Terms")
    save(fig, "idf_distribution.png", f"{len(df)} content terms of all {n} battle documents")

    # ---- time -----------------------------------------------------------
    years = [y for y in (year_of(d["date"]) for d in docs) if y]
    centuries = Counter((y - 1) // 100 + 1 for y in years)
    print(f"\nBattles with a parsable year: {len(years)} (range {min(years)}-{max(years)})")
    fig, ax = plt.subplots(figsize=(6, 3))
    keys = sorted(centuries)
    ax.bar([str(k) for k in keys], [centuries[k] for k in keys], color="#55a868")
    ax.set_xlabel("Century")
    ax.set_ylabel("Battles")
    save(fig, "battles_by_century.png", f"{len(years)} of {n} battles (those with a parsable year)")

    by_century = defaultdict(list)
    for d in docs:
        if year_of(d["date"]):
            by_century[(year_of(d["date"]) - 1) // 100 + 1].append(d["battle_id"])
    big = {c: ids for c, ids in sorted(by_century.items()) if len(ids) >= MIN_GROUP}
    print(f"Most distinctive terms per century (centuries with >= {MIN_GROUP} battles):")
    for c, terms in distinctive_terms(big, doc_terms).items():
        print(f"  {c:2d}th ({len(big[c]):3d}): {', '.join(terms)}")

    # ---- data quality ---------------------------------------------------
    excluded = load(EXCLUDED)
    if excluded:
        print(f"\nExcluded from the lists as not battles: {len(excluded)} "
              f"({dict(Counter(x['reason'] for x in excluded))})")
    print(f"Dates: {dict(Counter(d['date_source'] or 'missing' for d in docs))} "
          f"(Wikidata, or parsed from the infobox text to ISO)")

    # ---- missing data and country --------------------------------------
    fig, ax = plt.subplots(figsize=(5, 3))
    ax.barh(list(present), [100 * v / n for v in present.values()], color="#c44e52")
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of documents with the field")
    save(fig, "field_coverage.png", f"All {n} battle documents")

    fig, ax = plt.subplots(figsize=(4, 3))
    by_country = Counter("+".join(d["country"]) for d in docs)
    ax.bar(list(by_country), list(by_country.values()), color="#8172b2")
    ax.set_ylabel("Documents")
    save(fig, "documents_by_country.png", f"All {n} battle documents, by source list")

    # ---- locations -----------------------------------------------------
    n_cmd = [len(d["commanders"]) for d in docs]
    print(f"\nCommanders per document: mean {statistics.mean(n_cmd):.1f}, max {max(n_cmd)}")

    locations = load(LOCATIONS)
    if locations:
        # a battle's location can be a city ("Salvador") or a whole country ("Brasil"),
        # so count battles per country and per specific place separately
        country_of = {l["location_id"]: l["present_country"] for l in locations}
        loc_of = {b["battle_id"]: l for l in locations for b in l["battles"]}
        battle_country = Counter(
            country_of[loc_of[d["battle_id"]]["location_id"]] if d["battle_id"] in loc_of else None for d in docs
        )
        country_level = [l for l in locations if l["level"] == "country"]
        specific = Counter({l["name"]: len(l["battles"]) for l in locations if l["level"] != "country"})
        geo = Counter(l["geonames"]["match"] if l["geonames"] else "none" for l in locations)
        historical = [l["name"] for l in locations if l["country"] and l["present_country"]
                      and l["country"] != l["present_country"]]

        print(f"\nLocations: {len(locations)} ({sum(l['location_id'].startswith('Q') for l in locations)} on Wikidata)")
        print(f"  battles located only by country: {sum(len(l['battles']) for l in country_level)} "
              f"({', '.join(f'{l['name']} {len(l['battles'])}' for l in country_level)})")
        print(f"  battles with no known country:   {battle_country[None]}")
        print(f"  linked to GeoNames: {dict(geo)}")
        print(f"  Wikidata country differs from present-day country ({len(historical)}): {', '.join(historical)}")
        print("  battles by present-day country:", ", ".join(
            f"{k} ({v})" for k, v in battle_country.most_common() if k))
        print("  most frequent specific places:  ", ", ".join(f"{k} ({v})" for k, v in specific.most_common(8)))

        by_country = defaultdict(list)
        for d in docs:
            if d["battle_id"] in loc_of and country_of[loc_of[d["battle_id"]]["location_id"]]:
                by_country[country_of[loc_of[d["battle_id"]]["location_id"]]].append(d["battle_id"])
        big = {c: ids for c, ids in sorted(by_country.items(), key=lambda kv: -len(kv[1])) if len(ids) >= MIN_GROUP}
        print(f"  most distinctive terms per present-day country (countries with >= {MIN_GROUP} battles):")
        for c, terms in distinctive_terms(big, doc_terms).items():
            print(f"    {c} ({len(big[c])}): {', '.join(terms)}")

        # the PT/BR tag is the list a battle came from, not where it happened
        for tag in ("PT", "BR"):
            where = Counter(
                country_of[loc_of[d["battle_id"]]["location_id"]] or "?"
                for d in docs if tag in d["country"] and d["battle_id"] in loc_of
            )
            print(f"  {tag} list, fought in: " + ", ".join(f"{k} ({v})" for k, v in where.most_common(6)))

        top = [(k, v) for k, v in battle_country.most_common() if k][:12]
        other = n - sum(v for _, v in top)
        fig, ax = plt.subplots(figsize=(6, 4))
        names = [k for k, _ in top] + ["other / unknown"]
        ax.barh(names[::-1], ([v for _, v in top] + [other])[::-1], color="#4c72b0")
        ax.set_xlabel("Battles")
        save(fig, "battles_by_location_country.png", f"All {n} battles (top {len(top)} countries, rest grouped)")

    points = [(d["location"]["coordinates"], d["country"]) for d in docs if d["location"]["coordinates"]]
    fig, ax = plt.subplots(figsize=(7, 4))
    for tag, color in (("PT", "#4c72b0"), ("BR", "#55a868")):
        ps = [c for c, t in points if tag in t]
        ax.scatter([c[1] for c in ps], [c[0] for c in ps], s=10, alpha=0.6, color=color, label=f"{tag} list")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.legend()
    save(fig, "battle_map.png", f"{len(points)} of {n} battles (those with coordinates)")

    # ---- commanders -----------------------------------------------------
    commanders = load(COMMANDERS)
    if commanders:
        per = [len(c["battles"]) for c in commanders]
        cit = Counter(x for c in commanders for x in c["citizenship"])
        print(f"\nCommanders: {len(commanders)} ({sum(c['commander_id'].startswith('Q') for c in commanders)} on Wikidata)")
        print(f"  linked to Wikidata by: {dict(Counter(c['resolved_by'] or 'not linked' for c in commanders))}")
        print(f"  battles per commander: mean {statistics.mean(per):.1f}, max {max(per)}, "
              f"in more than one battle: {sum(p > 1 for p in per)}")
        print("  most battles:  ", ", ".join(f"{c['name']} ({len(c['battles'])})" for c in commanders[:8]))
        print("  citizenship:   ", ", ".join(f"{k} ({v})" for k, v in cit.most_common(8)))

        fig, ax = plt.subplots(figsize=(6, 4))
        top = sorted(commanders, key=lambda c: -len(c["battles"]))[:15]
        ax.barh([c["name"] for c in top][::-1], [len(c["battles"]) for c in top][::-1], color="#8172b2")
        ax.set_xlabel("Battles")
        save(fig, "top_commanders.png", f"Top {len(top)} of {len(commanders)} commanders, by number of battles")

    print(f"\nFigures saved in {FIG_DIR}")


if __name__ == "__main__":
    main()