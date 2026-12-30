from contextlib import asynccontextmanager
import json
import re
import threading
import time
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app import config, history
from app.graph import graph
from app.retrieval import warmup_models


@asynccontextmanager
async def lifespan(_app: FastAPI):
    history.init_db()
    if config.WARMUP_MODELS and not config.MODEL_SERVICE_URL:
        threading.Thread(target=warmup_models, daemon=True).start()
    yield


app = FastAPI(title="IT Support Copilot", lifespan=lifespan)


class ChatIn(BaseModel):
    message: str
    thread_id: str | None = None


def _resolve_thread_id(thread_id: str | None) -> str:
    cleaned = (thread_id or "").strip()
    return cleaned if cleaned else str(uuid.uuid4())


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


def _chunk_text(text: str) -> list[str]:
    # Split preserving whitespace so markdown formatting streams smoothly
    return re.findall(r"\S+\s*|\n+", text) or [text]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/threads")
def get_threads(limit: int = 20):
    return {"threads": history.list_threads(limit=limit)}


@app.get("/threads/{thread_id}")
def get_thread_messages(thread_id: str, limit: int = 50):
    return {"thread_id": thread_id, "messages": history.get_messages(thread_id, limit=limit)}


@app.delete("/threads/{thread_id}")
def remove_thread(thread_id: str):
    deleted = history.delete_thread(thread_id)
    return {"deleted": deleted, "thread_id": thread_id}


@app.post("/chat")
def chat(body: ChatIn):
    t = time.time()
    thread_id = _resolve_thread_id(body.thread_id)
    prior_messages = history.get_messages(thread_id, limit=12)
    history_text = history.format_history(prior_messages)

    try:
        out = graph.invoke(
            {
                "question": body.message,
                "history": history_text,
                "retries": 0,
                "steps": [],
            },
            config={"recursion_limit": 15},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e

    latency = round(time.time() - t, 2)
    result = {
        "thread_id": thread_id,
        "answer": out["answer"],
        "path": out["path"],
        "sources": out.get("sources", []),
        "grounded": out.get("grounded", False),
        "steps": out.get("steps", []),
        "latency": latency,
    }

    history.append_message(thread_id, "user", body.message)
    history.append_message(
        thread_id,
        "assistant",
        out["answer"],
        metadata={
            "path": result["path"],
            "sources": result["sources"],
            "grounded": result["grounded"],
            "steps": result["steps"],
            "latency": latency,
        },
    )
    return result


@app.post("/chat/stream")
def chat_stream(body: ChatIn):
    thread_id = _resolve_thread_id(body.thread_id)
    prior_messages = history.get_messages(thread_id, limit=12)
    history_text = history.format_history(prior_messages)

    def event_generator():
        t = time.time()
        yield _sse({"type": "thread", "thread_id": thread_id})

        final_state: dict = {}
        try:
            for update in graph.stream(
                {
                    "question": body.message,
                    "history": history_text,
                    "retries": 0,
                    "steps": [],
                },
                config={"recursion_limit": 15},
                stream_mode="updates",
            ):
                for node_name, node_output in update.items():
                    if isinstance(node_output, dict):
                        final_state.update(node_output)
                    yield _sse({"type": "step", "node": node_name})

            answer = final_state.get("answer", "")
            for token in _chunk_text(answer):
                yield _sse({"type": "token", "content": token})

            latency = round(time.time() - t, 2)
            result = {
                "type": "done",
                "thread_id": thread_id,
                "answer": answer,
                "path": final_state.get("path", "FALLBACK"),
                "sources": final_state.get("sources", []),
                "grounded": final_state.get("grounded", False),
                "steps": final_state.get("steps", []),
                "latency": latency,
            }

            history.append_message(thread_id, "user", body.message)
            history.append_message(
                thread_id,
                "assistant",
                answer,
                metadata={
                    "path": result["path"],
                    "sources": result["sources"],
                    "grounded": result["grounded"],
                    "steps": result["steps"],
                    "latency": latency,
                },
            )
            yield _sse(result)
        except Exception as e:
            yield _sse({"type": "error", "detail": str(e)})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
