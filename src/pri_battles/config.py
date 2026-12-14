"""All paths and configs for the project"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Data
DATA_DIR = ROOT / "data"
SOLR_DOCS_PATH = DATA_DIR / "solr" / "battles.json"
EMBEDDINGS_DIR = DATA_DIR / "embeddings"

# Solr configs
SOLR_DIR = ROOT / "solr"
SCHEMA_PATH = SOLR_DIR / "schema.json"
CHUNKS_SCHEMA_PATH = SOLR_DIR / "schema_chunks.json"
SYNONYMS_PATH = SOLR_DIR / "synonyms_pt.txt"
SETUPS_PATH = SOLR_DIR / "setups.json"
QUERIES_PATH = SOLR_DIR / "queries.json"

# Evaluation
EVAL_DIR = ROOT / "evaluation"
RUNS_DIR = EVAL_DIR / "runs"
JUDGMENTS_PATH = EVAL_DIR / "judgements.tsv"
RESULTS_PATH = EVAL_DIR / "results.md"
FIGURES_DIR = EVAL_DIR / "figures"
TREC_DIR = EVAL_DIR / "trec"

# Solr connection (can use .env in the future)
SOLR_URL = os.environ.get("SOLR_URL", "http://localhost:8983/solr").rstrip("/")
SOLR_BATTLES_CORE = os.environ.get("SOLR_BATTLES_CORE", "battles")
SOLR_CHUNKS_CORE = os.environ.get("SOLR_CHUNKS_CORE", "battles_chunks")
SOLR_BATTLES_CORE_URL = f"{SOLR_URL}/{SOLR_BATTLES_CORE}"
SOLR_SELECT_URL = f"{SOLR_BATTLES_CORE_URL}/select"

DEFAULT_DEPTH = 20

# EMBEDDINGS
DEFAULT_MODEL = "intfloat/multilingual-e5-base"
DEFAULT_MAX_WORDS = 220
DEFAULT_OVERLAP_WORDS = 40

# LLM (local, served by Ollama)
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
DEFAULT_LLM = os.environ.get("RERANK_LLM", "qwen3:8b")
