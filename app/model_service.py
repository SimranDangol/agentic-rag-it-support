"""Standalone FastAPI sidecar for embedding & cross-encoder reranking.

Run separately (`uvicorn app.model_service:app --port 8001`) and point the main
API at it via ``MODEL_SERVICE_URL=http://127.0.0.1:8001`` so the main API
starts immediately without loading PyTorch/sentence-transformers in-process.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.retrieval import get_embedder, get_reranker, warmup_models


@asynccontextmanager
async def lifespan(_app: FastAPI):
    warmup_models()
    yield


app = FastAPI(title="IT Support Model Sidecar", lifespan=lifespan)


class EmbedIn(BaseModel):
    text: str


class RerankIn(BaseModel):
    query: str
    texts: list[str]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/embed")
def embed(body: EmbedIn):
    emb = get_embedder()
    if emb is None:
        raise HTTPException(status_code=503, detail="Embedding model unavailable.")
    return {"embedding": emb.encode(body.text).tolist()}


@app.post("/rerank")
def rerank(body: RerankIn):
    if not body.texts:
        return {"scores": []}
    reranker = get_reranker()
    if reranker is None:
        raise HTTPException(status_code=503, detail="Reranker model unavailable.")
    scores = [float(s) for s in reranker.predict([(body.query, t) for t in body.texts])]
    return {"scores": scores}
