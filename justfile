_default:
    @just -l

[group: 'dev']
solr:
    @docker desktop start
    @wait
    @docker compose start

[group: 'dev']
ui:
    @uv run --no-sync uvicorn pri_battles.api:app --reload --port 8000

[group: 'solr']
index: embed
    @uv run --no-sync scripts/prepare_solr.py
    @uv run --no-sync scripts/index_solr.py

[group: 'solr']
embed:
    @uv run --no-sync scripts/build_embeddings.py

[group: 'eval']
evaluate:
    @uv run --no-sync scripts/evaluate.py
