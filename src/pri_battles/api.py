from fastapi.staticfiles import StaticFiles
from functools import lru_cache

from fastapi import FastAPI, Query, HTTPException

from pri_battles.config import DEFAULT_DEPTH, ROOT, SOLR_BATTLES_CORE
from pri_battles.retrieval import get_retriever, Retriever, list_retrievers
from pri_battles.retrieval.prf import PRFRetriever
from pri_battles.solr_client import SolrClient

app = FastAPI(title="Battle Search API")

UI_RETRIEVERS = [
    {"id": "setup_b", "label": "Lexical - Setup B (M2)", "description": "Portuguese BM25 + field & bigram boost"},
    {"id": "semantic_e5", "label": "Semantic - Multilingual E5", "description": "Chunked dense vectors (MaxP)"},
    {"id": "prf", "label": "Pseudo-Relevance Feedback (RM3)", "description": "Setup B + automatic query expansion"},
    {"id": "cross_encoder_bge_m3", "label": "Cross-Encoder Rerank (BGE-M3)", "description": "Setup B reranked by BGE-M3"},
    {"id": "llm_rerank", "label": "LLM Reranking (Ollama)", "description": "Setup B listwise reranked by local LLM"},
]
ALLOWED_IDS = {r["id"] for r in UI_RETRIEVERS}

# TODO: the retriever choice should be temporary for a better UX
@lru_cache(maxsize=8)
def _load_retriever(name: str) -> Retriever:
    ret = get_retriever(name)

    if isinstance(ret, PRFRetriever):
        # make prf stop writing prf_terms
        ret.terms_dir = None

    return ret

@app.get("/api/retrievers")
def list_all_retrievers() -> dict[str, list[dict[str, str]]]:
    registered = set(list_retrievers())
    return {"retriever": [r for r in UI_RETRIEVERS if r["id"] in registered]}


@app.get("/api/battles")
def list_all_battles() -> dict:
    """Return all indexed battles with coordinates and metadata for map exploration."""
    client = SolrClient(core=SOLR_BATTLES_CORE)
    try:
        resp = client.select(
            {
                "q": "*:*",
                "rows": 500,
                "fl": (
                    "id,name,wikipedia_url,country,date,date_text,year_start,year_end,"
                    "location_name,location_region,location_country,location_coords,commanders"
                ),
            }
        )
    except SystemExit as e:
        raise HTTPException(status_code=503, detail=str(e)) from e

    battles = []
    geolocated = 0
    for doc in resp["docs"]:
        lat, lon = None, None
        raw_coords = doc.get("location_coords")
        if raw_coords and "," in raw_coords:
            parts = raw_coords.split(",", 1)
            try:
                lat, lon = float(parts[0]), float(parts[1])
                geolocated += 1
            except ValueError:
                pass
        battles.append(
            {
                "id": doc["id"],
                "name": doc["name"],
                "url": doc.get("wikipedia_url", ""),
                "country": doc.get("country", []),
                "date": doc.get("date"),
                "date_text": doc.get("date_text"),
                "year_start": doc.get("year_start"),
                "year_end": doc.get("year_end"),
                "location_name": doc.get("location_name"),
                "location_region": doc.get("location_region"),
                "location_country": doc.get("location_country"),
                "commanders": doc.get("commanders", []),
                "lat": lat,
                "lon": lon,
            }
        )

    return {"total": len(battles), "geolocated": geolocated, "battles": battles}

@app.get("/api/search")
def search(
    q: str = Query(..., min_length=1, description="User search query"),
    retriever: str = Query("setup_b", description="Registered retriever name"),
    top_k: int = Query(DEFAULT_DEPTH, ge=0, le=500, description="Max results (0 = all)"),
) -> dict:

    if retriever not in ALLOWED_IDS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported retriever {retriever!r}. Allowed: {', '.join(sorted(ALLOWED_IDS))}"
        )

    try:
        ret = _load_retriever(retriever)
    except KeyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except (SystemExit, RuntimeError, OSError) as err:
        raise HTTPException(status_code=503, detail=str(err)) from err

    effective_top_k = 300 if top_k == 0 else top_k

    try:
        resp = ret.search(q.strip(), top_k=effective_top_k)
    except SystemExit as e:
        raise HTTPException(status_code=503, detail=str(e)) from e

    return {
        "query": q.strip(),
        "retriever": ret.name,
        "num_found": resp.num_found,
        "results": [hit.to_dict() for hit in resp.results],
    }

frontend_dir = ROOT / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
