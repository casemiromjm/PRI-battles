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
