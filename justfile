_default:
    @just -l

[group: 'dev']
solr:
    @docker desktop start
    @wait
    @docker compose start

[group: 'solr']
index:
    @uv run scripts/prepare_solr.py
    @uv run scripts/index_solr.py

[group: 'eval']
evaluate:
    @uv run scripts/evaluate.py
