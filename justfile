_default:
    @just -l

[group: 'dev']
requirements:
    @uv pip freeze > requirements.txt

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
trec_eval:
    @mkdir -p trec_eval
    @curl -sL https://github.com/usnistgov/trec_eval/archive/refs/heads/main.tar.gz | tar -xz --strip-components=1 -C trec_eval
    @make -C trec_eval

[group: 'eval']
evaluate:
    @uv run scripts/evaluate.py
