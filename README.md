# Search Engine over battles

Project developed in PRI course 2026/27 @ FEUP

## How to run

### Data gathering

To simplify venv management, use uv to run the project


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
uv run scripts/prepare_solr.py   # data/*.jsonl -> data/solr/{battles,locations,commanders}.json
uv run scripts/index_solr.py     # schema + indexing into the battles, locations and commanders cores
```

The Solr admin UI is at http://localhost:8983/solr/ (one core per document type: `battles`, `locations`, `commanders`).
If you had the old single `pri` core, recreate the container once: `docker compose up -d --force-recreate`

For stopping the container:

```sh
docker compose stop
```

For stopping and deleting the container:

```sh
docker compose down
```

## File structure
