"""Routing of the multi-agent graph behind POST /query. Agents and the LLM are replaced by fakes."""
import asyncio
import sys
import types

import pytest


@pytest.fixture
def orchestrator(monkeypatch):
    # Importing the Confluence client library is not needed to test routing.
    monkeypatch.setitem(sys.modules, "atlassian", types.SimpleNamespace(Confluence=object))
    import services.orchestration_service as service
    return service


def _run(service, monkeypatch, classification):
    """Run the real graph with a fixed classification; return the agents used and the final state."""
    called = []

    def agent(name):
        async def node(state):
            called.append(name)
            return {"raw_docs": []}
        return node

    async def contextualize(state): return {"reformulated_query": state["query"]}
    async def classify(state): return classification
    async def synthesize(state): return {"final_response": "answer"}

    for name in ("servicenow", "confluence", "milvus", "cloudwatch"):
        monkeypatch.setattr(service, f"node_{name}", agent(name))
    monkeypatch.setattr(service, "node_contextualize", contextualize)
    monkeypatch.setattr(service, "node_classifier", classify)
    monkeypatch.setattr(service, "node_synthesizer", synthesize)
    result = asyncio.run(service.build_resilient_graph().ainvoke({"query": "q", "raw_docs": []}))
    return sorted(called), result["final_response"]


ALL = ["cloudwatch", "confluence", "milvus", "servicenow"]


@pytest.mark.parametrize("intent, confidence, targets, expected", [
    ("product_query", 0.9, ["confluence"], ["confluence"]),
    ("product_query", 0.9, ["all"], ALL),
    ("general_query", 0.2, ["all"], ALL),
    ("product_query", 0.6, ["confluence"], ALL),   # unsure: ask every agent
    ("unexpected_label", 0.9, ["all"], ALL),
])
def test_every_classification_reaches_an_answer(orchestrator, monkeypatch, intent, confidence, targets, expected):
    called, answer = _run(orchestrator, monkeypatch,
                          {"intent": intent, "confidence": confidence, "target_agents": targets})
    assert called == expected
    assert answer == "answer"
