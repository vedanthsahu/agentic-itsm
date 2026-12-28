"""Recording and scoring the app's own answers. The app's answer code is real; its models, its LLM and Milvus are fakes."""
import json
from types import SimpleNamespace

import numpy as np
import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from evaluation.app_answers import context_recall, evaluate_app_answers, fact_share, record_app_answers
from evaluation.dataset import DatasetError, GoldenQuery, load_dataset
from evaluation.answers import load_answers

CORPUS = {"KB1:0": {"title": "VPN guide", "text": "Solution: Install version 5.2."},
          "KB1:1": {"title": "Printer guide", "text": "Solution: Restart the spooler."}}
DENSE = SimpleNamespace(ids=list(CORPUS), matrix=np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32))
QUERY = GoldenQuery("vpn", "vpn drops", {"KB1:0": 2}, "tester", facts=["Install version 5.2"],
                    reference="Install version 5.2.")


class FakeLlm(RunnableLambda):
    def __init__(self, service, kind, answer):
        self.prompts = []

        def reply(prompt):
            text = prompt.to_string()
            self.prompts.append(text)
            if "Optimized Search Query" in text:
                return AIMessage("vpn client version")
            if isinstance(answer, Exception):
                raise answer
            return AIMessage(answer)

        super().__init__(reply)
        self.structured = RunnableLambda(lambda _: service.QueryClassifier(query_type=kind))

    def with_structured_output(self, schema):
        return self.structured


@pytest.fixture
def app(monkeypatch):
    from services import milvus_service, query_service as service

    async def rerank(question, documents, top_k):
        return [{**d, "rerank_score": 1.0} for d in documents][:top_k]

    monkeypatch.setattr(service, "get_retrieval_model",
                        lambda: SimpleNamespace(encode=lambda text, **_: np.array([1.0, 0.0])))
    monkeypatch.setattr(service, "rerank_documents", rerank)
    monkeypatch.setattr(service.config, "RERANK_TOP_K", 1)
    monkeypatch.setattr(milvus_service, "_milvus_manager_instance", None)

    def use(kind="answerable_question", answer="<p>Install version 5.2.</p>"):
        llm = FakeLlm(service, kind, answer)
        monkeypatch.setattr(service, "get_llm", lambda: llm)
        return llm
    return SimpleNamespace(service=service, use=use)


def test_the_recorded_context_is_the_text_the_app_sent_to_its_llm(app):
    llm = app.use()
    [record] = record_app_answers([QUERY], CORPUS, DENSE)
    assert record["answer"] == "<p>Install version 5.2.</p>"
    assert record["search_query"] == "vpn client version"
    assert record["contexts"] == ["KB1:0"]
    assert "Install version 5.2." in record["context_text"]
    assert record["context_text"] in llm.prompts[-1]
    assert record["seconds"] >= 0


def test_the_app_is_left_as_it_was(app):
    app.use()
    before = app.service.retrieve_documents, app.service.build_context_with_images
    record_app_answers([QUERY], CORPUS, DENSE)
    assert (app.service.retrieve_documents, app.service.build_context_with_images) == before


def test_context_only_needs_no_llm(app, monkeypatch):
    monkeypatch.setattr(app.service, "get_llm", lambda: pytest.fail("the LLM was used"))
    [record] = record_app_answers([QUERY], CORPUS, DENSE, context_only=True)
    assert "answer" not in record and record["contexts"] == ["KB1:0"]
    assert "Install version 5.2." in record["context_text"]


def test_a_question_the_app_does_not_search_for_has_no_context(app):
    app.use(kind="needs_clarification", answer="Which VPN do you mean?")
    [record] = record_app_answers([QUERY], CORPUS, DENSE)
    assert record["contexts"] == [] and record["context_text"] == ""


def test_failures_are_recorded_and_repeated_failures_stop_the_run(app):
    app.use(answer=RuntimeError("no credit"))
    [record] = record_app_answers([QUERY], CORPUS, DENSE)
    assert "no credit" in record["error"] and "answer" not in record
    with pytest.raises(RuntimeError, match="3 answers in a row"):
        record_app_answers([QUERY] * 5, CORPUS, DENSE)


def test_a_hidden_reranker_failure_is_not_scored(app, monkeypatch):
    async def unranked(question, documents, top_k):
        return documents[:top_k]

    monkeypatch.setattr(app.service, "rerank_documents", unranked)
    with pytest.raises(RuntimeError, match="reranking failed"):
        record_app_answers([QUERY], CORPUS, DENSE, context_only=True)


# --- scores ---

class ContainsJudge:
    name = "contains"

    def supported_claims(self, claims, contexts):
        return [any(c in text for text in contexts) for c in claims]


def test_fact_share_ignores_case_and_line_breaks():
    assert fact_share(["Install version 5.2", "Buy a cable"], "Please install\n version 5.2.") == 0.5


def test_context_recall_separates_questions_with_one_and_with_several_facts():
    several = GoldenQuery("b", "?", {"KB1:0": 1}, "t", facts=["one", "two"])
    unlabelled = GoldenQuery("c", "?", {"KB1:0": 1}, "t")
    records = [{"query_id": "vpn", "context_text": "Install version 5.2."}, {"query_id": "b", "context_text": "one"},
               {"query_id": "c", "context_text": "x"}]
    assert context_recall(records, [QUERY, several, unlabelled]) == {
        "questions": 2, "context_recall": 0.75, "one_fact": 1.0, "several_facts": 0.5, "nothing_found": 0}


def test_scores_of_app_answers():
    def record(answer_id, **more):
        return {"answer_id": answer_id, "query_id": "vpn", "contexts": ["KB1:0"],
                "context_text": "Install version 5.2. Then reboot.", "seconds": 1.0, **more}

    result = evaluate_app_answers([
        record("good", answer="Install version 5.2."),
        record("half", answer="Then reboot. Call a friend."),
        record("declined", answer="I don't have enough information in the documents to answer this question."),
        record("asked back", answer="Which VPN?", contexts=[], context_text=""),
        record("failed", error="timeout")], [QUERY], ContainsJudge())
    assert result["faithfulness"] == 0.75           # good 1, half 0.5; the others make no claims from documents
    assert result["correctness"] == pytest.approx(1 / 4)  # every answered question counts, failures separately
    assert (result["answers"], result["declined"], result["no_search"], result["failed"]) == (4, 1, 1, 1)


def test_recorded_answers_can_be_loaded(tmp_path):
    path = tmp_path / "a.jsonl"
    path.write_text(json.dumps({"answer_id": "1", "contexts": ["KB1:0"], "context_text": "x", "error": "timeout"}))
    assert load_answers(path, CORPUS)[0]["error"] == "timeout"


def test_facts_and_reference_are_read_and_checked(tmp_path):
    good = {"query_id": "1", "query": "q", "relevant": {"d": 1}, "verified_by": "t", "facts": ["f"], "reference": "r"}
    (tmp_path / "corpus.jsonl").write_text(json.dumps({"doc_id": "d", "text": "t"}))
    (tmp_path / "queries.jsonl").write_text(json.dumps(good))
    [query] = load_dataset(tmp_path).queries
    assert query.facts == ["f"] and query.reference == "r"
    for bad in ({"facts": []}, {"facts": "f"}, {"facts": [""]}, {"reference": " "}):
        (tmp_path / "queries.jsonl").write_text(json.dumps({**good, **bad}))
        with pytest.raises(DatasetError, match=next(iter(bad))):
            load_dataset(tmp_path)
