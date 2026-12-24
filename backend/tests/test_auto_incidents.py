"""automatic incidents from log messages. ServiceNow, MongoDB, search and the LLM are fakes."""
import asyncio
import sys
import types
from datetime import timedelta

import pytest
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

ANALYSIS = {"work_notes": "w", "category": "c", "subcategory": "s", "description": "d",
            "short_description": "sd", "close_notes": "cn"}


class Collection:
    """The part of a MongoDB collection that the endpoint uses, including unique `_id`s."""

    def __init__(self, broken=False):
        self.docs, self.broken = {}, broken

    async def insert_one(self, doc):
        if self.broken:
            raise ConnectionError("mongo is down")
        self.docs[doc["_id"]] = doc

    async def update_one(self, query, update, upsert=False):
        if self.broken:
            raise ConnectionError("mongo is down")
        current = self.docs.get(query["_id"])
        if current and not current["claimed_at"] < query["claimed_at"]["$lt"]:
            raise DuplicateKeyError("duplicate _id")  # what an upsert does when the filter misses
        self.docs[query["_id"]] = {"_id": query["_id"], **update["$set"]}

    async def delete_one(self, query):
        self.docs.pop(query["_id"], None)


@pytest.fixture
def api(monkeypatch):
    if "atlassian" not in sys.modules:
        monkeypatch.setitem(sys.modules, "atlassian", types.SimpleNamespace(Confluence=object))
    import api.cloudwatch_incident_automate_api as module
    db = {name: Collection() for name in ("incidents", "notifications", "incident_log_claims")}
    tickets = []

    def create(payload):
        tickets.append(payload)
        return {"result": {"number": f"INC{len(tickets)}", "status": "New"}}

    async def fetch(query): return {}

    monkeypatch.setattr(module, "get_database", lambda: db)
    monkeypatch.setattr(module, "create_snow_ticket", create)
    monkeypatch.setattr(module, "update_snow_incident", lambda *a: {})
    monkeypatch.setattr(module, "create_query", lambda log: "q")
    monkeypatch.setattr(module, "fetch_raw_data_for_cloudwatch_incident", fetch)
    monkeypatch.setattr(module, "analyze_retrieval_results", lambda *a: dict(ANALYSIS))
    module.test_db, module.test_tickets = db, tickets
    return module


def ingest(api, message):
    return asyncio.run(api.ingest_log(api.LogPayload(message=message)))


def test_incident_and_notification_are_stored(api):
    assert ingest(api, "ERROR vault down")["status"] == "logged"
    assert [d["incident_id"] for d in api.test_db["incidents"].docs.values()] == ["INC1"]
    assert len(api.test_db["notifications"].docs) == 1


def test_repeated_log_creates_one_ticket(api):
    ingest(api, "2026-12-24 10:00:01,123 ERROR vault down request=0b9c1a52-6c1e-4d0f-9a55-0c6a1f6f2b11")
    second = ingest(api, "2026-12-24T10:05:09Z ERROR vault down request=7d1f0f0e-1111-4c4c-8b8b-aaaaaaaaaaaa")
    assert second["status"] == "duplicate"
    assert len(api.test_tickets) == 1


def test_different_errors_create_separate_tickets(api):
    ingest(api, "ERROR HTTP 500 vault down")
    ingest(api, "ERROR HTTP 503 vault down")
    assert len(api.test_tickets) == 2


def test_same_log_creates_a_ticket_again_after_the_window(api):
    ingest(api, "ERROR vault down")
    for claim in api.test_db["incident_log_claims"].docs.values():
        claim["claimed_at"] -= timedelta(hours=25)
    ingest(api, "ERROR vault down")
    assert len(api.test_tickets) == 2


def test_failed_ticket_can_be_retried(api, monkeypatch):
    create = api.create_snow_ticket
    monkeypatch.setattr(api, "create_snow_ticket", lambda payload: {"error": "down"})
    with pytest.raises(HTTPException) as error:
        ingest(api, "ERROR vault down")
    assert error.value.status_code == 502
    monkeypatch.setattr(api, "create_snow_ticket", create)
    assert ingest(api, "ERROR vault down")["status"] == "logged"


def test_ticket_is_still_created_when_mongodb_is_down(api):
    for name in api.test_db:
        api.test_db[name] = Collection(broken=True)
    assert ingest(api, "ERROR vault down")["status"] == "logged"
    assert len(api.test_tickets) == 1


def test_direct_endpoint_rejects_a_duplicate(api):
    payload = api.IncidentPayload(**ANALYSIS)
    asyncio.run(api.create_incident_cloudwatchlogs(payload, log_messages="ERROR x"))
    with pytest.raises(HTTPException) as error:
        asyncio.run(api.create_incident_cloudwatchlogs(payload, log_messages="ERROR x"))
    assert error.value.status_code == 409
