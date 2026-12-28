"""The made-up ITSM data and the stand-ins for ServiceNow and Milvus. No services or models needed."""
import asyncio
import json
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
import uvicorn

from demo_data.generator import generate, write_dataset
from demo_data.milvus import DemoMilvusClient
from demo_data.servicenow import create_app
from evaluation.dataset import load_dataset

BASE = "/api/x_itsm/agentic_itsm_incident_create"


# --- generator ---

def test_same_seed_gives_the_same_data_and_another_seed_does_not():
    assert generate(3) == generate(3)
    assert generate(3).incidents != generate(4).incidents


def test_the_golden_dataset_is_valid_and_large_enough(tmp_path):
    write_dataset(generate(1), tmp_path)
    ds = load_dataset(tmp_path)
    assert Counter(q.split for q in ds.queries) == {"dev": 100, "test": 100}
    assert len({q.query.lower() for q in ds.queries}) == 200
    assert "synthetic" in ds.queries[0].verified_by


def test_tuning_and_test_questions_are_about_different_problems():
    problems = {split: {q["query_id"].split("-")[0] for q in generate(1).queries if q["split"] == split}
                for split in ("dev", "test")}
    assert problems["dev"] and problems["test"]
    assert not problems["dev"] & problems["test"]


def test_a_question_about_one_cause_is_answered_only_by_documents_about_that_cause():
    data = generate(1)
    query = next(q for q in data.queries if q["query_id"] == "vpn-cause-1")
    texts = [d["text"] for d in data.corpus if d["doc_id"] in query["relevant"]]
    assert len(texts) == 4
    assert all("5.2" in t for t in texts)


def test_a_broad_question_names_the_cause_each_document_covers():
    query = next(q for q in generate(1).queries if q["query_id"] == "vpn-broad-1")
    assert set(query["aspects"]) == set(query["relevant"])
    assert len(set(query["aspects"].values())) == 3


def test_routine_incidents_are_in_the_corpus_but_answer_nothing():
    data = generate(1, routine=10)
    judged = {d for q in data.queries for d in q["relevant"]}
    assert len([i for i in data.incidents if i["Number"] not in judged]) == 10


def test_answers_have_supported_and_unsupported_claims():
    kinds = {c["kind"]: c["supported"] for a in generate(1).answers for c in a["claims"]}
    assert kinds == {"correct": True, "wrong": False, "invented": False}


def test_the_saved_golden_dataset_matches_the_generator():
    folder, data = Path(__file__).parents[1] / "evaluation" / "golden" / "demo", generate(1)
    for name in ("corpus", "queries", "answers"):
        saved = [json.loads(line) for line in (folder / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()]
        assert saved == getattr(data, name), "run: python -m demo_data write --out evaluation/golden/demo"


# --- ServiceNow stand-in, called over real HTTP by the app's own functions ---

@pytest.fixture
def servicenow(monkeypatch):
    server = uvicorn.Server(uvicorn.Config(create_app(seed=1), host="127.0.0.1", port=0, ws="none", log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "the server did not start"
        time.sleep(0.02)
    url = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    monkeypatch.setenv("SERVICENOW_BASE_URL", url)
    monkeypatch.setenv("SERVICENOW_USERNAME", "demo")
    monkeypatch.setenv("SERVICENOW_PASSWORD", "demo")
    yield url
    server.should_exit = True
    thread.join(10)


def test_the_app_can_read_create_and_update_incidents(servicenow, monkeypatch):
    try:
        import atlassian  # noqa: F401
    except ImportError:  # only imported by the module below, not used here
        monkeypatch.setitem(sys.modules, "atlassian", SimpleNamespace(Confluence=None))
    from cloudwatch_utils.cloudwatch_incident_automate_helper import update_snow_incident
    from services.snow_create_ticket_service import create_snow_ticket
    from services.snow_fetch_closed_incidents_service import get_closed_incidents

    cases = get_closed_incidents()["result"]["cases"]
    assert cases == generate(1).incidents

    created = create_snow_ticket({"short_description": "Coffee machine is down", "description": "No power"})
    number = created["result"]["number"]
    assert number not in {c["Number"] for c in cases}
    assert "error" not in update_snow_incident(number, "Checked the fuse")

    found = get_closed_incidents(number.lower())["result"]["cases"]
    assert [c["Number"] for c in found] == [number]
    assert found[0]["Short Description"] == "Coffee machine is down"
    assert found[0]["Work Notes"] == "Checked the fuse"


def test_an_unknown_incident_cannot_be_updated(servicenow):
    r = httpx.post(servicenow + "/api/x_itsm/agentic_itsm_ai_agent/incident_update", auth=("demo", "demo"),
                   json={"incident_number": "INC9999999", "work_notes": "x"})
    assert r.status_code == 404


def test_wrong_credentials_are_refused(servicenow):
    assert httpx.get(servicenow + BASE + "/query", auth=("demo", "wrong")).status_code == 401
    assert httpx.get(servicenow + BASE + "/query").status_code == 401


def test_random_incidents(servicenow):
    get = lambda **p: httpx.get(servicenow + "/demo/incidents", auth=("demo", "demo"), params=p)
    assert len(get(count=5).json()) == 5
    assert get(count=5, seed=2).json() == get(count=5, seed=2).json()
    assert get(count=5, seed=2).json() != get(count=5, seed=3).json()
    assert get(count=100000).status_code == 422


# --- Milvus stand-in, searched through the app's own manager ---

ROWS = [
    {"vector": [1.0, 0.0], "text": "a", "file_id": "f1", "chunk_index": 0, "tenant_id": "t1"},
    {"vector": [0.9, 0.1], "text": "b", "file_id": "f2", "chunk_index": 0, "tenant_id": "t2"},
    {"vector": [0.0, 1.0], "text": "c", "file_id": "f3", "chunk_index": 1, "tenant_id": "t1"},
]


def search(filter_expression="", top_k=10):
    from services.milvus_service import MilvusManager
    manager = MilvusManager()
    manager.client = DemoMilvusClient(ROWS)
    return asyncio.run(manager.search_similar_vectors(np.array([1.0, 0.0]), top_k, filter_expression))


def test_nearest_rows_come_first():
    found = search(top_k=2)
    assert [d["text"] for d in found] == ["a", "b"]
    assert found[0]["distance"] == 0


def test_the_access_filters_of_the_app_are_applied():
    assert [d["text"] for d in search('tenant_id == "t1"')] == ["a", "c"]
    ids = json.dumps(["f2", "f3"])
    assert [d["text"] for d in search(f'tenant_id == "t1" and file_id in {ids}')] == ["c"]


def test_a_filter_it_does_not_understand_is_an_error_and_not_ignored():
    with pytest.raises(ValueError):
        asyncio.run(DemoMilvusClient(ROWS).search("c", [[1.0, 0.0]], filter='text like "a%"'))
