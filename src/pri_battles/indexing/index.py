"""Apply schema, managed synonyms, ParamSets, and (re)index battles in Solr.

Safe to run several times: field types and fields are added the first time and replaced
afterwards, and the core is emptied before indexing.
"""

import argparse
import json
from pathlib import Path

from pri_battles.config import (
    SOLR_URL,
    SOLR_BATTLES_CORE,
    SOLR_CHUNKS_CORE,
    DEFAULT_MODEL, DEFAULT_MAX_WORDS,
)
from pri_battles.solr_client import SolrClient
from pri_battles.indexing.schema import apply_schema
from pri_battles.indexing.battles import run_indexing
from pri_battles.indexing.chunks import run_chunk_indexing

def main() -> None:
    parser = argparse.ArgumentParser(description="Apply schema, synonyms, ParamSets, and index documents in Solr.")

    parser.add_argument("step", nargs="?", default="all", choices=["battles", "chunks", "all"], help="target to index (default: all)")

    parser.add_argument("--url", default=SOLR_URL, help="Solr base URL")
    parser.add_argument("--core", default=None, help="Override Solr core name (used with 'battles' or 'chunks')")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Embeddings model name (use with 'chunks' or 'all')")
    parser.add_argument("--max-words", "-mw", default=DEFAULT_MAX_WORDS, help="Max words size for chunks (use with 'chunks' or 'all'")
    parser.add_argument("--overlap-words", "-ow", default=DEFAULT_MAX_WORDS, help="Overlapping words size for chunks (use with 'chunks' or 'all'")

    args = parser.parse_args()

    if args.step == "all" and args.core:
        raise SystemExit("Cannot use --core with 'all' (it indexes two different cores)")

    if args.step in ("battles", "all"):
        run_indexing(base_url=args.url, core=args.core or SOLR_BATTLES_CORE)
    if args.step in ("chunks", "all"):
        run_chunk_indexing(base_url=args.url, core=args.core or SOLR_CHUNKS_CORE, model=args.model, max_words=args.max_words, overlap_words=args.overlap_words)
