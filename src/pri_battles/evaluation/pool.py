import csv
import json
from pathlib import Path
from typing import Any

from pri_battles.config import QUERIES_PATH, JUDGMENTS_PATH, DEFAULT_DEPTH, ROOT

COLUMNS = ["need", "doc_id", "name", "pooled_by", "relevance", "judge", "notes", "url"]

def load_queries(path: Path = QUERIES_PATH) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))["queries"]

def read_judgements(path: Path = JUDGMENTS_PATH) -> dict[tuple[str, str], dict[str, str]]:
    if not path.exists():
        return {}
    with open(path, encoding="utf-8", newline="") as f:
        return {(row["need"], row["doc_id"]): row for row in csv.DictReader(f, delimiter="\t")}

def grades_for(judgements: dict[tuple[str, str], dict[str, str]], need: str):
    """doc_id -> relevance (0/1) for the judged documents of one need."""
    out: dict[str, int] = {}
    for (n, doc), row in judgements.items():
        value = row["relevance"].strip()

        if n == need and value:
            if value not in ("0", "1"):
                raise SystemExit(f"{JUDGMENTS_PATH.name}: need {n}, {row['name']}: relevance must be 0 or 1, got {value!r}")

            out[doc] = int(value)

    return out

def _parse_pooled(row: dict[str, str]) -> dict[str, int]:
    """Read pooled_by ('setup_a:1,setup_b:2') or legacy rank_A/rank_B columns."""
    ranks: dict[str, int] = {}
    raw = row.get("pooled_by", "").strip()

    if raw:
        for item in raw.split(","):
            if ":" in item:
                name, rank = item.rsplit(":", 1)
                ranks[name.strip()] = int(rank)
    else:
        if row.get("rank_A", "").strip():
            ranks["setup_a"] = int(row["rank_A"])
        if row.get("rank_B", "").strip():
            ranks["setup_b"] = int(row["rank_B"])

    return ranks

def _format_pooled(ranks: dict[str, int]) -> str:
    return ",".join(f"{name}:{ranks[name]}" for name in sorted(ranks))

def update_pool(queries: list[dict[str, Any]], runs: dict[str, dict[str, Any]], depth: int = DEFAULT_DEPTH, path: Path = JUDGMENTS_PATH) -> None:
    """Merge top-k results from any N runs into judgements.tsv, keeping all existing judgements."""
    existing = read_judgements(path)
    pooled_ranks: dict[tuple[str, str], dict[str, int]] = {}
    rows: dict[tuple[str, str], dict[str, str]] = {}

    for key, row in existing.items():
        ranks = _parse_pooled(row)

        for run_name in runs:
            ranks.pop(run_name, None)

        pooled_ranks[key] = ranks
        rows[key] = {c: row.get(c, "") for c in COLUMNS}

    for q in queries:
        need = str(q["id"])
        for run_name, run in runs.items():
            if need not in run:
                continue
            for d in run[need]["results"]:
                key = (need, d["id"])

                if key not in rows:
                    rows[key] = {c: "" for c in COLUMNS} | {"need": need, "doc_id": d["id"]}
                    pooled_ranks[key] = {}

                rows[key]["name"] = d["name"]
                rows[key]["url"] = d["url"]
                pooled_ranks[key][run_name] = int(d["rank"])

    for key, row in rows.items():
        row["pooled_by"] = _format_pooled(pooled_ranks[key])

    def best_rank(row: dict[str, str]) -> int:
        ranks = pooled_ranks[(row["need"], row["doc_id"])].values()
        return min(ranks) if ranks else depth + 1

    ordered = sorted(rows.values(), key=lambda r: (int(r["need"]), best_rank(r), r["name"]))
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, delimiter="\t")
        writer.writeheader()
        writer.writerows(ordered)

    judged = sum(1 for r in ordered if r["relevance"].strip())

    print(f"Pool: {len(ordered)} documents in {path.relative_to(ROOT)} ({judged} judged)")
