"""Executable records of known bugs whose fixes change production behaviour and so need
approval. `strict=True` makes a test fail
once its bug is fixed: then delete the xfail marker and keep the test."""
import asyncio

import pytest

from test_person_from_login import ANN

known_bug = lambda issue: pytest.mark.xfail(strict=True, raises=AssertionError, reason=issue)


@known_bug("tenant/category filter is computed but not applied")
def test_offline_endpoint_applies_the_tenant_filter(monkeypatch):
    import api.ask_snow_offline as api
    used = {}

    class History:
        async def load(self): ...
        def add_user_message(self, **kw): return "p"
        async def add_ai_message(self, **kw): ...

    async def permissions(email): return 'tenant_id == "t1"'
    async def ready(): ...
    async def answer(question, history, security_filter):
        used["filter"] = security_filter
        return {"answer": "a"}

    monkeypatch.setattr(api, "get_user_permissions_filter", permissions)
    monkeypatch.setattr(api, "ensure_milvus_loaded", ready)
    monkeypatch.setattr(api, "get_chat_history", lambda *a, **k: History())
    monkeypatch.setattr(api, "generate_answer_from_question", answer)
    asyncio.run(api.ask_question(api.QuestionRequest(question="q"), user=ANN))
    assert 'tenant_id == "t1"' in used["filter"]


def _load_twice(monkeypatch):
    """Simulate two process starts against the same Milvus collection."""
    import utils.database
    from services.milvus_service import MilvusManager
    doc = {"_id": "m1", "file_id": "f1", "filename": "a.pdf", "text": "t", "tenant_id": "t1",
           "category": "public", "embedding": [0.0] * MilvusManager.EMBEDDING_DIM}

    class Cursor:
        def __init__(self): self.left = [doc]
        def __aiter__(self): return self
        async def __anext__(self):
            if not self.left:
                raise StopAsyncIteration
            return self.left.pop()

    class Database:
        class docs_embeddings:
            find = staticmethod(lambda *a: Cursor())

    class Client:
        rows = []
        async def insert(self, collection_name, data): self.rows.extend(data)
        async def query(self, collection_name, filter, output_fields):
            return [row for row in self.rows if f'"{row["mongo_id"]}"' in filter]

    monkeypatch.setattr(utils.database, "get_database", Database)

    async def start():
        manager = MilvusManager()
        manager.client = Client()
        await manager.ensure_milvus_loaded()

    asyncio.run(start())
    asyncio.run(start())
    return Client.rows


def test_restart_does_not_duplicate_vectors(monkeypatch):
    assert len(_load_twice(monkeypatch)) == 1


def test_migrated_rows_keep_tenant(monkeypatch):
    assert all("tenant_id" in row for row in _load_twice(monkeypatch))


def test_reranker_failure_returns_original_order(monkeypatch):
    """Current, intended fallback; the evaluator bypasses it so failures stay visible."""
    import services.reranker_service as service

    def broken():
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(service, "get_reranker", broken)
    docs = [{"text": str(i)} for i in range(5)]
    assert asyncio.run(service.rerank_documents("q", docs, top_k=3)) == docs[:3]


@pytest.mark.parametrize("reply, expected", [("[1]", [1]), ("not json", [0, 1, 2]), ("[]", [0, 1, 2])])
def test_llm_filter_keeps_order_and_fails_open(monkeypatch, reply, expected):
    """The LLM step in the live path selects incidents; it does not rank them."""
    import services.rag_snow_service_live as live
    from langchain_core.language_models.fake_chat_models import FakeListChatModel
    monkeypatch.setattr(live, "get_llm", lambda: FakeListChatModel(responses=[reply]))
    incidents = [{"Number": f"INC{i}"} for i in range(3)]
    result = asyncio.run(live.llm_filter_incidents("q", "k", incidents))
    assert result == [incidents[i] for i in expected]
