# Search Engine over battles

Project developed in PRI course 2026/27 @ FEUP

## How to run

### Data gathering

To simplify venv management, use uv to run the project

If your machine has a NVDIA GPU, you can use GPU embbeddings. Otherwise, you can use the CPU version.

```sh
uv sync --extra [cpu|gpu]
```

```sh
uv run main.py
```

### Solr

If running for the first time:

```sh
docker compose up -d
```

When running after this:

```sh
# if just is available 
just solr

# otherwise
docker compose start
```

To build the Solr documents, apply the schema ([solr/schema.json](solr/schema.json)) and index
(safe to re-run, the core is emptied first):

```sh
# start Solr + schema + indexing, all in one
./startup.sh

# or, with Solr already running
just index

# otherwise
uv run scripts/prepare_solr.py   # data/*.jsonl -> data/solr/battles.json
uv run scripts/index_solr.py     # schema, synonyms, setups + indexing into the `battles` core
```

The Solr admin UI is at http://localhost:8983/solr/#/battles. There is one core, `battles`: the battle is
the retrieval unit, and each battle document includes its location and commanders.
If you had older cores (`pri`, `locations`, `commanders`), recreate the container once: `docker compose up -d --force-recreate`

### Retrieval setups (M2)

Two setups are compared, both defined in [solr/setups.json](solr/setups.json) and stored in the
`battles` core as ParamSets, so a query only needs `useParams`:

- `setup_a` (baseline): lowercase-only analysis, `name` + `text`, no boosts;
- `setup_b` (tuned): Portuguese analysis (stopwords, stemming, accent folding), query-time synonyms
  ([solr/synonyms_pt.txt](solr/synonyms_pt.txt)), location/commander fields, boosts, phrase boost, minimum match.

```sh
curl "http://localhost:8983/solr/battles/select?q=Wellington&useParams=setup_b"
```

In the admin UI, put `useParams=setup_b` in *Raw Query Parameters*. After editing the setups or the
synonyms, re-run `uv run scripts/index_solr.py`.

### Evaluation (M2)

Information needs: [docs/deliverables/m2/information_needs.md](docs/deliverables/m2/information_needs.md).
Queries: [solr/queries.json](solr/queries.json).

```sh
uv run scripts/evaluate.py run       # (Solr running) top 20 of both setups -> evaluation/runs/, pool -> evaluation/judgments.tsv
uv run scripts/evaluate.py metrics   # judgments -> evaluation/results.md + evaluation/figures/*.pdf
```

To check the metrics with the official [trec_eval](https://github.com/usnistgov/trec_eval)
(build it once with `git clone https://github.com/usnistgov/trec_eval.git && cd trec_eval && make`):

```sh
uv run scripts/evaluate.py trec --trec-eval trec_eval/trec_eval
```

This writes `evaluation/trec/qrels.txt` and `run_setup_a.txt` / `run_setup_b.txt` (TREC format), runs
trec_eval on them with `-m all_trec`, as in the course tutorial (full output saved next to them), and compares
P@5, P@10, MAP, nDCG@10, R-Precision, MRR, 11-point average and bpref with `evaluate.py`'s own.

To judge, fill the `relevance` column of `evaluation/judgments.tsv` (1 relevant, 0 not relevant),
following each need's narrative. Re-running `run` keeps the judgments already
made; `metrics` shows how many are still missing.

For stopping the container:

```sh
docker compose stop
```

For stopping and deleting the container:

```sh
docker compose down
```
