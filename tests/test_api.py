import asyncio
import json
from unittest.mock import patch

import httpx

from app import config, history
from app.api import app


async def _request(method: str, path: str, **kwargs) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, path, **kwargs)


def test_health():
    response = asyncio.run(_request("GET", "/health"))
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_chat_requires_message():
    response = asyncio.run(_request("POST", "/chat", json={}))
    assert response.status_code == 422


def test_persistent_history_crud(tmp_path, monkeypatch):
    db_file = tmp_path / "test_conversations.db"
    monkeypatch.setattr(config, "CONVERSATION_DB_PATH", str(db_file))

    history.append_message("t1", "user", "My VPN keeps dropping")
    history.append_message(
        "t1",
        "assistant",
        "Try reconnecting GlobalProtect.",
        metadata={"path": "KNOWLEDGE BASE", "sources": ["vpn_guide.md"]},
    )

    msgs = history.get_messages("t1")
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[1]["path"] == "KNOWLEDGE BASE"
    assert msgs[1]["sources"] == ["vpn_guide.md"]

    formatted = history.format_history(msgs)
    assert "User: My VPN keeps dropping" in formatted
    assert "Assistant: Try reconnecting GlobalProtect." in formatted

    threads = history.list_threads()
    assert len(threads) == 1
    assert threads[0]["thread_id"] == "t1"
    assert threads[0]["message_count"] == 2

    assert history.delete_thread("t1") is True
    assert history.get_messages("t1") == []


def test_chat_persists_history_and_passes_context(tmp_path, monkeypatch):
    db_file = tmp_path / "chat_history.db"
    monkeypatch.setattr(config, "CONVERSATION_DB_PATH", str(db_file))

    captured_inputs = []

    def fake_invoke(state, config=None):
        captured_inputs.append(state)
        return {
            "answer": "Reset it at account.xyz.example.",
            "path": "KNOWLEDGE BASE",
            "sources": ["password_reset.md"],
            "grounded": True,
            "steps": [{"node": "route", "sec": 0.1}],
        }

    with patch("app.api.graph.invoke", side_effect=fake_invoke):
        r1 = asyncio.run(_request("POST", "/chat", json={"message": "How do I reset my password?"}))
        assert r1.status_code == 200
        d1 = r1.json()
        tid = d1["thread_id"]
        assert tid
        assert captured_inputs[0]["history"] == ""

        r2 = asyncio.run(
            _request(
                "POST",
                "/chat",
                json={"message": "What if I don't get the email?", "thread_id": tid},
            )
        )
        assert r2.status_code == 200
        assert "How do I reset my password?" in captured_inputs[1]["history"]

    hist_resp = asyncio.run(_request("GET", f"/threads/{tid}"))
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()["messages"]) == 4


def test_chat_stream_sse(tmp_path, monkeypatch):
    db_file = tmp_path / "stream_history.db"
    monkeypatch.setattr(config, "CONVERSATION_DB_PATH", str(db_file))

    def fake_stream(state, config=None, stream_mode="updates"):
        yield {"route": {"route": "small_talk"}}
        yield {
            "direct": {
                "answer": "Hello! How can I help?",
                "path": "DIRECT",
                "sources": [],
                "grounded": True,
                "steps": [{"node": "route", "sec": 0.05}, {"node": "direct", "sec": 0.1}],
            }
        }

    async def _run_stream():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            async with client.stream(
                "POST",
                "/chat/stream",
                json={"message": "hi there", "thread_id": "stream-1"},
            ) as resp:
                assert resp.status_code == 200
                assert "text/event-stream" in resp.headers["content-type"]
                lines = [line async for line in resp.aiter_lines()]
                return [json.loads(line[6:]) for line in lines if line.startswith("data: ")]

    with patch("app.api.graph.stream", side_effect=fake_stream):
        events = asyncio.run(_run_stream())

    types = [e["type"] for e in events]
    assert "thread" in types
    assert "step" in types
    assert "token" in types
    assert types[-1] == "done"
    assert events[-1]["answer"] == "Hello! How can I help?"
    assert events[-1]["thread_id"] == "stream-1"

    msgs = history.get_messages("stream-1")
    assert len(msgs) == 2
