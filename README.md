# Search Engine over Battles

Project developed in the PRI course (2026/27 @ FEUP) - an information retrieval search engine over historical battles of Portugal and Brazil.

## Project structure

```text
src/pri_battles/
├── config.py          # Central paths & Solr settings (env-overridable)
├── solr_client.py     # Shared Solr HTTP client (GET/POST /select, schema, update)
├── indexing/          # Solr doc preparation, indexing, and M3 embedding cache helpers
├── retrieval/         # Retriever ABC, Solr ParamSet retrievers, and M3 plugin registry
└── evaluation/        # pytrec_eval metrics, run-agnostic pooling, N-run runner & PR plots

scripts/               # Thin CLI entrypoints (prepare_solr, index_solr, evaluate, mm_check) + M1 scrapers
solr/                  # Declarative Solr schema, synonyms, ParamSets, and queries
data/                  # M1 JSONL collection, Solr docs, and gitignored M3 embeddings cache
evaluation/            # Judgements, saved runs, TREC exports, reports, and PR curves
tests/                 # Fast offline unit tests
docs/                  # Milestone deliverables (m1, m2, m3) and notes
```

## Setup

Use [`uv`](https://docs.astral.sh/uv/) to manage the Python virtual environment. Choose the PyTorch extra that matches your hardware (NVIDIA GPU vs. CPU-only):

```sh
# CPU-only
uv sync --extra cpu

# NVIDIA GPU (CUDA 12.8)
uv sync --extra gpu
```

> **Important:** Because `cpu` and `gpu` are optional extras, running plain `uv run ...` afterwards will re-sync without the extra and replace your PyTorch wheel. Pass `--no-sync` (e.g., `uv run --no-sync ...`) or export `UV_NO_SYNC=1` in your shell after syncing once.

## How to run

### 1. Data gathering (M1, optional)

The processed M1 collection (`data/battles.jsonl`, `data/locations.jsonl`, `data/commanders.jsonl`) is already committed. Only run this if you want to re-scrape Wikipedia/Wikidata from scratch:

```sh
uv run --no-sync main.py
```

### 2. Solr & indexing

Start Solr (first time):

```sh
docker compose up -d
```

Start an existing container afterwards:

```sh
# Docker Desktop (macOS/Windows/Linux Desktop)
just solr

# Plain Docker Engine
docker compose start
```

Build the Solr documents, apply the schema ([solr/schema.json](solr/schema.json)), load synonyms/ParamSets, and index into the `battles` core (safe to re-run — the core is emptied first):

```sh
# Start Solr + schema + indexing in one command
./startup.sh

# Or, with Solr already running
just index

# Or manually
uv run --no-sync scripts/prepare_solr.py   # data/*.jsonl -> data/solr/battles.json
uv run --no-sync scripts/index_solr.py     # schema, synonyms, setups + indexing
```

The Solr admin UI is at [http://localhost:8983/solr/#/battles](http://localhost:8983/solr/#/battles). There is one core, `battles`: each battle document includes its denormalized location and commander fields.

If you have older cores (`pri`, `locations`, `commanders`), recreate the container once: `docker compose up -d --force-recreate`.

To stop or remove the container:

```sh
docker compose stop   # stop container, keep data
docker compose down   # stop and delete container
```

### 3. Retrieval setups & adding M3 approaches

Lexical setups are defined in [solr/setups.json](solr/setups.json) and stored in the `battles` core as ParamSets (`useParams`):

- `setup_a` (baseline): lowercase-only analysis (`text_basic`), `name` + `text`, no boosts;
- `setup_b` (tuned): Portuguese analysis (`text_pt_folded`: stopwords, protected light stemming, accent folding, query-time synonyms from [solr/synonyms_pt.txt](solr/synonyms_pt.txt)), location/commander fields, field boosts, phrase & bigram boosts (`pf`, `pf2`), and `mm=1`.

```sh
curl "http://localhost:8983/solr/battles/select?q=Wellington&useParams=setup_b"
```

In the admin UI, put `useParams=setup_b` in *Raw Query Parameters*. After editing `solr/setups.json` or `solr/synonyms_pt.txt`, re-run `uv run --no-sync scripts/index_solr.py`.

#### Adding a new M3 retriever

All retrieval approaches share the `Retriever` interface in [src/pri_battles/retrieval/base.py](src/pri_battles/retrieval/base.py):

1. Create your module in `src/pri_battles/retrieval/` (e.g., `semantic.py`, `hybrid.py`, `rerank.py`, `rewrite.py`) implementing `Retriever` (`name: str` and `search(query, top_k=20, filters=None) -> QueryResponse`).
2. Register a lazy factory in `CUSTOM_RETRIEVERS` inside [src/pri_battles/retrieval/registry.py](src/pri_battles/retrieval/registry.py) (so heavy ML models only load when requested).
3. Run and evaluate it immediately with `scripts/evaluate.py --runs ...` (no edits to evaluation code needed).

### 4. Evaluation

Information needs: [docs/deliverables/m2/information_needs.md](docs/deliverables/m2/information_needs.md).
Queries: [solr/queries.json](solr/queries.json).

```sh
# Run all registered retrievers (or pass --runs to pick specific ones)
# Saves top-k to evaluation/runs/<name>.json and updates the pool in evaluation/judgements.tsv
uv run --no-sync scripts/evaluate.py run
uv run --no-sync scripts/evaluate.py run --runs setup_a setup_b

# Compute metrics & PR curves from saved runs (does not need Solr)
uv run --no-sync scripts/evaluate.py metrics
uv run --no-sync scripts/evaluate.py metrics --runs setup_a setup_b --out evaluation/results_m3.md --figures evaluation/figures_m3
```

Metrics (`P@5`, `P@10`, `AP`/`MAP`, `nDCG@10`, `R-Prec`, `RR`/`MRR`, `11pt`, and `bpref`) are computed directly with [pytrec-eval-terrier](https://pypi.org/project/pytrec-eval-terrier/) (embedded `trec_eval` C bindings installed automatically by `uv`).

To export standard TREC-format files (`evaluation/trec/qrels.txt` and `run_<name>.txt`) and save per-need and mean `pytrec_eval` tables (`trec_eval_<name>.txt`):

```sh
uv run --no-sync scripts/evaluate.py trec
uv run --no-sync scripts/evaluate.py trec --runs setup_a setup_b
```

To judge newly pooled documents, fill the `relevance` column of [evaluation/judgements.tsv](evaluation/judgements.tsv) (`1` relevant, `0` not relevant) following each need's narrative. Re-running `run` preserves all existing judgments and appends only newly discovered documents; `metrics` reports how many documents in each top-10 are still unjudged.

### 5. Testing

Run the offline unit test suite (verifies metrics, M2 reproducibility, document prep, and the retriever registry):

```sh
just test
# or
uv run --no-sync python -m unittest discover -s tests -v
```
