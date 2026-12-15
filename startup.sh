#!/usr/bin/env bash
# Starts Solr and loads the schema + documents (M2).
# Same idea as the course's startup.sh: one command to get a working search system.
set -euo pipefail
cd "$(dirname "$0")"

docker compose up -d

echo "Waiting for Solr..."
until curl -sf "http://localhost:8983/solr/battles/admin/ping" > /dev/null; do sleep 1; done

uv run --no-sync scripts/prepare_solr.py   # data/*.jsonl -> data/solr/battles.json
uv run --no-sync scripts/index_solr.py     # schema, synonyms, setups + indexing into the `battles` and battles_chunks core

echo "Ready: http://localhost:8983/solr/#/battles/query"
