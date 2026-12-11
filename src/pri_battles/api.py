from fastapi.staticfiles import StaticFiles
from functools import lru_cache

from fastapi import FastAPI, Query, HTTPException

from pri_battles.retrieval import get_retriever, Retriever, list_retrievers
from pri_battles.config import DEFAULT_DEPTH, ROOT

app = FastAPI(title="Battle Search API")

# TODO: the retriever choice should be temporary for a better UX
@lru_cache(maxsize=8)
def _load_retriever(name: str) -> Retriever:
    return get_retriever(name)

@app.get("/api/retrievers")
def list_all_retrievers() -> dict[str, list[str]]:
    return {"retriever": list_retrievers()}

@app.get("/api/search")
def search(
    q: str = Query(..., min_length=1, description="User search query"),
    retriever: str = Query("setup_b", description="Registered retriever name"),
    top_k: int = Query(DEFAULT_DEPTH, ge=1, le=100),
) -> dict:
    try:
        ret = _load_retriever(retriever)
    except KeyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    try:
        resp = ret.search(q.strip(), top_k=top_k)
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
