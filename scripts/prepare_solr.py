"""CLI entrypoint: build data/solr/battles.json from the M1 JSONL collection."""

from pri_battles.indexing.prepare import main

if __name__ == "__main__":
    main()
