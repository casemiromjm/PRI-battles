_default:
    @just -l

[group: 'dev']
solr:
    @docker desktop start
    @wait
    @docker compose start

[group: 'solr']
index:
    @uv run --no-sync scripts/prepare_solr.py
    @uv run --no-sync scripts/index_solr.py

[group: 'solr']
embed:
    @uv run --no-sync scripts/build_embeddings.py

[group: 'eval']
evaluate:
    @uv run --no-sync scripts/evaluate.py

[group: 'dev']
test:
    @uv run --no-sync python -m unittest discover -s tests -v
