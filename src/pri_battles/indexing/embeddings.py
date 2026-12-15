"""Chunk battle articles and compute/cache dense embeddings for M3 search

Keeping embedding generation separate from Solr indexing lets you cache vectors under
`data/embeddings/<model_slug>.json` (gitignored) so re-indexing or tweaking lexical
ParamSets does not require re-encoding all 238 battles.
"""

import json
import argparse
from pathlib import Path
from typing import Any

from pri_battles.config import ROOT, EMBEDDINGS_DIR, DEFAULT_MODEL, DEFAULT_MAX_WORDS, DEFAULT_OVERLAP_WORDS, SOLR_DOCS_PATH

def _passage_prefix(model_name: str) -> str:
    """Gets the passage prefix for e5 models. e5 requires 'passage: '."""
    return "passage: " if "e5" in model_name.lower() else ""

def query_prefix(model_name: str) -> str:
    """Gets the query prefix for e5 models. e5 requires 'query: '."""
    return "query: " if "e5" in model_name.lower() else ""

def get_embedding_cache_path(
    model_name: str = DEFAULT_MODEL,
    max_words: int = DEFAULT_MAX_WORDS,
    overlap_word: int = DEFAULT_OVERLAP_WORDS,
    embeddings_dir: Path = EMBEDDINGS_DIR
) -> Path:
    slug = model_name.replace("/", "__").replace(" ", "_")
    return embeddings_dir / f"{slug}_mw{max_words}_ow{overlap_word}.jsonl"

def _battle_header(doc: dict[str, Any]) -> str:
    parts = [doc["name"]]
    loc = ", ".join(
        filter(None, [doc.get("location_name"), doc.get("location_region"), doc.get("location_country")])
    )

    if loc:
        parts.append(f"Local: {loc}")
    if doc.get("commanders"):
        parts.append(f"Comandantes: {', '.join(doc['commanders'][:6])}")

    return ". ".join(parts) + "."

def _split_text(
    text: str,
    max_words: int = DEFAULT_MAX_WORDS,
    overlap_words: int = DEFAULT_OVERLAP_WORDS,
) -> list[str]:
    if overlap_words >= max_words:
        raise ValueError("overlap_words must be smaller than max_words")

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        return []

    chunks: list[str] = []
    current_words: list[str] = []
    stride: int = max_words - overlap_words

    for para in paragraphs:
        p_words = para.split()

        if len(p_words) > max_words:
            if current_words:
                chunks.append(" ".join(current_words))
                current_words = []

            for start in range(0, len(p_words), stride):
                window = p_words[start : start + max_words]
                chunks.append(" ".join(window))

                if start + max_words >= len(p_words):
                    break
            continue

        if current_words and (len(current_words) + len(p_words)) > max_words:
            chunks.append(" ".join(current_words))
            current_words = current_words[-overlap_words:] if overlap_words else []

        current_words.extend(p_words)

    if current_words:
        chunks.append(" ".join(current_words))

    return chunks

def chunk_battle(
    doc: dict[str, Any],
    max_words: int = DEFAULT_MAX_WORDS,
    overlap_word: int = DEFAULT_OVERLAP_WORDS,
) -> list[dict[str, Any]]:
    header = _battle_header(doc)
    body_chunks = _split_text(doc.get("text", ""), max_words=max_words, overlap_words=overlap_word) or [""]

    return [
        {
            "id": f"{doc['id']}#{i}",
            "battle_id": doc["id"],
            "chunk_index": i,
            "name": doc["name"],
            "wikipedia_url": doc.get("wikipedia_url", ""),
            "chunk_text": f"{header}\n{body}".strip(),
        }
        for i, body in enumerate(body_chunks)
    ]

def build_embeddings(
    model_name: str = DEFAULT_MODEL,
    max_words: int = DEFAULT_MAX_WORDS,
    overlap_words: int = DEFAULT_OVERLAP_WORDS,
    batch_size: int = 32,
    docs_path: Path = SOLR_DOCS_PATH,
    embeddings_dir: Path = EMBEDDINGS_DIR
) -> Path:
    # having an import in the middle of the code is counter intuitive, but this is good for better performance
    from sentence_transformers import SentenceTransformer

    docs = json.loads(docs_path.read_text(encoding="utf-8"))
    chunks = [c for doc in docs for c in chunk_battle(doc, max_words=max_words, overlap_word=overlap_words)]
    passage_prefix = _passage_prefix(model_name)
    texts = [f"{passage_prefix}{c['chunk_text']}" for c in chunks]

    print(f"Enconding {len(chunks)} chunks from {len(docs)} battles with {model_name}...")
    model = SentenceTransformer(model_name)
    vectors = model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=True,
    )

    out_path = get_embedding_cache_path(model_name, max_words, overlap_words, embeddings_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for chunk, vec in zip(chunks, vectors):
            record = chunk | {"vector": [round(float(x), 6) for x in vec]}
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"Wrote {len(chunks)} chunk vectors (dim={vectors.shape[1]}) to {out_path.relative_to(ROOT)}")
    return out_path

def main() -> None:
        parser = argparse.ArgumentParser(description="Chunk battles and compute cached dense embeddings.")
        parser.add_argument("--model", default=DEFAULT_MODEL)
        parser.add_argument("--max-words", type=int, default=DEFAULT_MAX_WORDS)
        parser.add_argument("--overlap", type=int, default=DEFAULT_OVERLAP_WORDS)
        parser.add_argument("--batch-size", type=int, default=32)
        args = parser.parse_args()

        build_embeddings(args.model, args.max_words, args.overlap, args.batch_size)
