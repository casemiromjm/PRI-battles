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

For stopping the container:

```sh
docker compose stop
```

For stopping and deleting the container:

```sh
docker compose down
```

## File structure
