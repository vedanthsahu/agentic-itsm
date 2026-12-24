"""Behaviour when a service is down, slow or not configured. No real service is contacted."""
import asyncio
import sys
import types

import pytest
from fastapi import HTTPException


@pytest.fixture
def broken_milvus():
    from services.milvus_service import MilvusManager

    class Client:
        async def search(self, **kwargs):
            raise ConnectionError("milvus is down")

    manager = MilvusManager()
    manager.client = Client()
    return manager


def test_search_outage_is_not_reported_as_no_results(broken_milvus):
    """Regression test for a fixed bug."""
    with pytest.raises(HTTPException) as error:
        asyncio.run(broken_milvus.search_similar_vectors([0.0]))
    assert error.value.status_code == 503
    assert "unavailable" in error.value.detail


def test_unreachable_milvus_gives_503(monkeypatch):
    """Regression test for a fixed bug."""
    import services.milvus_service as service

    async def fail(cls):
        raise ConnectionError("cannot connect")

    monkeypatch.setattr(service, "_milvus_manager_instance", None)
    monkeypatch.setattr(service.MilvusManager, "get_instance", classmethod(fail))
    with pytest.raises(HTTPException) as error:
        asyncio.run(service.ensure_milvus_loaded())
    assert error.value.status_code == 503


def test_offline_search_returns_reranked_documents(monkeypatch):
    """the async reranker was not awaited, so every question with results failed."""
    import services.rag_snow_service_offline as service
    docs = [{"text": "a"}, {"text": "b"}]

    async def search(*args, **kwargs): return docs
    async def rerank(question, documents, top_k): return documents[:1]

    monkeypatch.setattr(service, "get_retrieval_model",
                        lambda: types.SimpleNamespace(encode=lambda *a, **k: [0.0]))
    monkeypatch.setattr(service, "search_similar_vectors", search)
    monkeypatch.setattr(service, "rerank_documents", rerank)
    assert asyncio.run(service.retrieve_documents("q", "")) == docs[:1]


@pytest.fixture
def orchestration(monkeypatch):
    if "atlassian" not in sys.modules:
        monkeypatch.setitem(sys.modules, "atlassian", types.SimpleNamespace(Confluence=object))
    import services.orchestration_service as service
    monkeypatch.setattr(service, "NODE_RETRY_POLICY",
                        service.NODE_RETRY_POLICY._replace(initial_interval=0))
    return service


def test_agent_is_retried_after_a_temporary_error(orchestration):
    """Regression test for a fixed bug."""
    attempts = []

    async def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise ConnectionError("temporary")
        return {"raw_docs": ["found"]}

    assert asyncio.run(orchestration.safe_fetch("Test", flaky)) == {"raw_docs": ["found"]}


@pytest.mark.parametrize("error, expected_attempts", [
    (ConnectionError("down"), 3),
    (HTTPException(status_code=503), 1),  # already final: retrying only makes the user wait
])
def test_failing_agent_is_skipped(orchestration, error, expected_attempts):
    attempts = []

    async def broken():
        attempts.append(1)
        raise error

    assert asyncio.run(orchestration.safe_fetch("Test", broken)) == {"raw_docs": []}
    assert len(attempts) == expected_attempts


def _guardrail_call(monkeypatch, **settings):
    import utils.guardrail as guardrail
    calls = []

    class Client:
        def apply_guardrail(self, **kwargs):
            calls.append(kwargs)
            return {"action": "NONE", "assessments": [{}]}

    for name, value in settings.items():
        monkeypatch.setattr(guardrail.config, name, value)
    monkeypatch.setattr(guardrail, "SKIP_GUARDRAIL", False)
    monkeypatch.setattr(guardrail, "_get_client", Client)
    guardrail.apply_aws_guardrail("hello")
    return calls[0]["guardrailIdentifier"], calls[0]["guardrailVersion"]


def test_guardrail_uses_the_configured_id(monkeypatch):
    """Regression test for a fixed bug."""
    assert _guardrail_call(monkeypatch, GUARDRAIL_IDENTIFIER="mine", GUARDRAIL_VERSION="7") == ("mine", "7")


def test_guardrail_defaults_are_unchanged(monkeypatch):
    monkeypatch.delenv("GUARDRAIL_IDENTIFIER", raising=False)
    from config import Config
    assert (Config.GUARDRAIL_IDENTIFIER, Config.GUARDRAIL_VERSION) == ("aig3f2568t21", "1")


def _readiness(monkeypatch, **results):
    import api.health as health

    def check(ok):
        async def run():
            if not ok:
                raise ConnectionError("secret-host:27017 refused")
        return run

    monkeypatch.setattr(health, "CHECKS", {name: check(ok) for name, ok in results.items()})
    response = asyncio.run(health.readiness())
    return response.status_code, response.body.decode()


def test_ready_when_required_services_answer(monkeypatch):
    status, body = _readiness(monkeypatch, mongodb=True, milvus=True, elasticsearch=False)
    assert status == 200
    assert '"elasticsearch":"unavailable"' in body


def test_not_ready_when_a_required_service_is_down(monkeypatch):
    status, body = _readiness(monkeypatch, mongodb=True, milvus=False, elasticsearch=True)
    assert status == 503
    assert "secret-host" not in body


def test_incident_refresh_survives_a_failure(monkeypatch):
    """Regression test for a fixed bug."""
    import services.elastic_incident_service as service
    runs = []

    def index():
        runs.append(1)
        if len(runs) == 1:
            raise RuntimeError("ServiceNow is down")

    monkeypatch.setattr(service, "index_incidents", index)

    async def scenario():
        task = asyncio.create_task(service.refresh_incidents(interval_minutes=0.0001))
        while len(runs) < 3:
            await asyncio.sleep(0.005)
        task.cancel()

    asyncio.run(asyncio.wait_for(scenario(), timeout=5))


def test_incident_refresh_can_be_limited_to_startup(monkeypatch):
    import services.elastic_incident_service as service
    runs = []
    monkeypatch.setattr(service, "index_incidents", lambda: runs.append(1))
    asyncio.run(asyncio.wait_for(service.refresh_incidents(interval_minutes=0), timeout=5))
    assert runs == [1]


@pytest.fixture
def silent_milvus(monkeypatch):
    """A Milvus that never answers, which is how the real client behaves when the server is down."""
    import services.milvus_service as service
    clients = []

    class Client:
        def __init__(self, **kwargs):
            self.closed = False
            clients.append(self)

        async def has_collection(self, **kwargs):
            await asyncio.Event().wait()

        async def close(self):
            self.closed = True

    monkeypatch.setattr(service, "AsyncMilvusClient", Client)
    monkeypatch.setattr(service, "_milvus_manager_instance", None)
    monkeypatch.setattr(service.MilvusManager, "_instance", None)
    monkeypatch.setattr(service.MilvusManager, "_creation_lock", asyncio.Lock())
    monkeypatch.setattr(service, "_retry_connection_at", 0.0, raising=False)
    monkeypatch.setattr(service.config, "MILVUS_CONNECT_TIMEOUT_SECONDS", 0.05, raising=False)
    return service, clients


def test_milvus_that_does_not_answer_gives_503(silent_milvus):
    """every document question waited forever."""
    service, clients = silent_milvus
    with pytest.raises(HTTPException) as error:
        asyncio.run(asyncio.wait_for(service.get_milvus_manager(), timeout=2))
    assert error.value.status_code == 503
    assert clients[0].closed


def test_requests_during_an_outage_do_not_each_wait(silent_milvus):
    service, clients = silent_milvus

    async def scenario():
        return await asyncio.gather(*(service.get_milvus_manager() for _ in range(5)), return_exceptions=True)

    results = asyncio.run(asyncio.wait_for(scenario(), timeout=2))
    assert [r.status_code for r in results] == [503] * 5
    assert len(clients) == 1


def test_milvus_is_tried_again_after_the_pause(silent_milvus, monkeypatch):
    service, clients = silent_milvus
    monkeypatch.setattr(service, "RECONNECT_PAUSE_SECONDS", 0)
    for _ in range(2):
        with pytest.raises(HTTPException):
            asyncio.run(service.get_milvus_manager())
    assert len(clients) == 2


def test_search_has_a_time_limit():
    """Without one, the Milvus client retries for minutes when the server goes away."""
    from services.milvus_service import MilvusManager
    calls = []

    class Client:
        async def search(self, **kwargs):
            calls.append(kwargs)
            return [[]]

    manager = MilvusManager()
    manager.client = Client()
    asyncio.run(manager.search_similar_vectors([0.0]))
    assert calls[0]["timeout"] > 0
