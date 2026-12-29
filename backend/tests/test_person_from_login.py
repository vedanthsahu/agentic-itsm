"""Endpoints work for the person who is logged in, whatever the request claims."""
import importlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from utils.login import LoggedInUser, current_user

ANN = LoggedInUser(user_id="u1", email="ann@example.com", tenant_id="t1", roles=("user",), session_id="s1")


@pytest.fixture
def client_for():
    def build(module):
        app = FastAPI()
        app.include_router(module.router)
        app.dependency_overrides[current_user] = lambda: ANN
        return TestClient(app)
    return build


@pytest.mark.parametrize("name, method, path, body", [
    ("ask", "POST", "/ask", {"question": "q"}),
    ("query", "POST", "/query", {"question": "q"}),
    ("ask_graph", "POST", "/ask_graph", {"question": "q"}),
    ("ask_snow_live", "POST", "/asksnowlive", {"question": "q"}),
    ("ask_snow_offline", "POST", "/asksnowoffline", {"question": "q"}),
    ("confluence_api", "POST", "/confluence-api", {"question": "q"}),
    ("chat_history", "GET", "/chat-history/c1?user_email=bob@example.com", None),
    ("chat_history", "DELETE", "/chat-history/c1?user_email=bob@example.com", None),
])
def test_chats_belong_to_the_person_who_is_logged_in(monkeypatch, client_for, name, method, path, body):
    if name in ("query", "confluence_api"):
        pytest.importorskip("atlassian")
    module = importlib.import_module(f"api.{name}")
    asked_for = []

    async def permissions(email):
        asked_for.append(email)
        return "true"

    async def ready(): ...

    def history(*args, user_email, **kwargs):
        asked_for.append(user_email)
        raise RuntimeError("far enough")

    monkeypatch.setattr(module, "get_chat_history", history)
    monkeypatch.setattr(module, "get_user_permissions_filter", permissions, raising=False)
    monkeypatch.setattr(module, "ensure_milvus_loaded", ready, raising=False)
    monkeypatch.setattr(module, "apply_aws_guardrail", lambda text: {"action": "NONE"}, raising=False)
    client_for(module).request(method, path, json=body)
    assert set(asked_for) == {"ann@example.com"}


def test_categories_are_those_of_the_own_tenant(monkeypatch, client_for):
    import types
    import api.tenents as module

    class Categories:
        async def find_one(self, query): return {"category": [query["tenantId"]]}

    monkeypatch.setattr(module, "get_database", lambda: types.SimpleNamespace(category=Categories()))
    assert client_for(module).get("/doc-category?tenant_id=other").json() == {"category": ["t1"]}
