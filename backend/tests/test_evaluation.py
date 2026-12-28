"""Unit tests for the evaluation package. No services, models or network needed."""
import json

import numpy as np
import pytest
from sklearn.metrics import ndcg_score

from evaluation import metrics as m
from evaluation.dataset import DatasetError, add_typo, convert_beir, load_dataset
from evaluation.retrievers import InMemoryBM25, mmr, rrf, weighted_sum
from evaluation.runner import Runner, bootstrap_delta, compare, to_markdown

GRADES = {"a": 2, "b": 1, "c": 1, "z": 0}
RANKED = ["x", "a", "b", "y"]


# --- metrics (expected values worked out by hand) ---

def test_binary_metrics():
    assert m.precision_at_k(RANKED, GRADES, 3) == pytest.approx(2 / 3)
    assert m.recall_at_k(RANKED, GRADES, 3) == pytest.approx(2 / 3)
    assert m.f1_at_k(RANKED, GRADES, 3) == pytest.approx(2 / 3)
    assert m.recall_at_k(RANKED, GRADES, 1) == 0
    assert m.f1_at_k(RANKED, GRADES, 1) == 0
    assert m.hit_rate_at_k(RANKED, GRADES, 1) == 0
    assert m.hit_rate_at_k(RANKED, GRADES, 2) == 1
    assert m.reciprocal_rank(RANKED, GRADES) == 0.5
    assert m.reciprocal_rank(["x"], GRADES) == 0


def test_precision_divides_by_k_for_short_lists():
    assert m.precision_at_k(["a"], GRADES, 5) == pytest.approx(1 / 5)


def test_min_grade_changes_what_counts_as_relevant():
    assert m.recall_at_k(RANKED, GRADES, 3, min_grade=2) == 1
    assert m.precision_at_k(RANKED, GRADES, 3, min_grade=2) == pytest.approx(1 / 3)


def test_grade_zero_is_not_relevant():
    assert m.hit_rate_at_k(["z"], GRADES, 1) == 0


def test_duplicates_count_once():
    assert m.precision_at_k(["a", "a", "a"], GRADES, 3) == pytest.approx(1 / 3)
    assert m.ndcg_at_k(["a", "a", "b", "c"], GRADES, 3) == pytest.approx(1)


def test_ndcg_uses_grades():
    assert m.ndcg_at_k(["a", "b", "c"], GRADES, 3) == pytest.approx(1)
    assert m.ndcg_at_k(["b", "a", "c"], GRADES, 3) < 1
    assert m.ndcg_at_k(["b", "a"], GRADES, 3, "exponential") < m.ndcg_at_k(["b", "a"], GRADES, 3)


@pytest.mark.parametrize("k", [1, 3, 10])
def test_ndcg_matches_sklearn(k):
    rng = np.random.default_rng(1)
    for _ in range(20):
        grades = rng.integers(0, 4, 12)
        if not grades.any():
            continue
        scores = rng.permutation(12)
        ranked = [str(i) for i in np.argsort(-scores)]
        ours = m.ndcg_at_k(ranked, {str(i): int(g) for i, g in enumerate(grades)}, k)
        assert ours == pytest.approx(ndcg_score([grades], [scores], k=k))


def test_invalid_input_is_rejected():
    with pytest.raises(ValueError):
        m.precision_at_k(RANKED, GRADES, 0)
    with pytest.raises(ValueError):
        m.ndcg_at_k(RANKED, GRADES, 3, "other")
    with pytest.raises(ValueError):
        m.mean_metrics([])


def test_pooled_recall_weighs_every_relevant_document_and_the_mean_every_question():
    many = {str(i): 1 for i in range(12)}
    pairs = [(["a", "b", "x"], {"a": 1, "b": 1, "c": 1, "d": 1}), (["0", "x", "y"], many)]
    assert np.mean([m.recall_at_k(r, g, 3) for r, g in pairs]) == pytest.approx((2 / 4 + 1 / 12) / 2)
    assert m.pooled_recall_at_k(pairs, 3) == pytest.approx(3 / 16)


def test_recall_ceiling_is_the_score_of_a_perfect_search():
    grades = [{"a": 1, "b": 1, "c": 2, "d": 1, "z": 0}, {str(i): 1 for i in range(12)}]
    assert m.recall_ceiling_at_k(grades, 3) == pytest.approx({"macro": (3 / 4 + 3 / 12) / 2, "micro": 6 / 16})
    assert m.recall_ceiling_at_k([{"a": 1}], 3) == {"macro": 1.0, "micro": 1.0}


# --- dataset ---

def write(tmp_path, queries, corpus=({"doc_id": "d1", "text": "t"},)):
    (tmp_path / "queries.jsonl").write_text("\n".join(map(json.dumps, queries)), encoding="utf-8")
    (tmp_path / "corpus.jsonl").write_text("\n".join(map(json.dumps, corpus)), encoding="utf-8")
    return tmp_path


GOOD = {"query_id": "q1", "query": "vpn", "relevant": {"d1": 2}, "verified_by": "tester", "split": "dev"}


def test_load_dataset(tmp_path):
    ds = load_dataset(write(tmp_path, [GOOD]), "dev")
    assert ds.queries[0].relevant == {"d1": 2}
    with pytest.raises(DatasetError, match="no queries"):
        load_dataset(tmp_path, "test")


@pytest.mark.parametrize("change, message", [
    ({"verified_by": ""}, "verified_by"),
    ({"relevant": {}}, "relevant"),
    ({"relevant": {"d1": 0}}, "grade > 0"),
    ({"relevant": {"d1": 1.5}}, "integer"),
    ({"relevant": {"nope": 1}}, "not in corpus"),
])
def test_bad_queries_are_rejected(tmp_path, change, message):
    with pytest.raises(DatasetError, match=message):
        load_dataset(write(tmp_path, [{**GOOD, **change}]))


def test_duplicate_query_id_is_rejected(tmp_path):
    with pytest.raises(DatasetError, match="duplicate"):
        load_dataset(write(tmp_path, [GOOD, GOOD]))


def test_convert_beir(tmp_path):
    convert_beir({
        "corpus.jsonl": '{"_id": "d1", "title": "T", "text": "x"}\n',
        "queries.jsonl": '{"_id": "1", "text": "q"}\n{"_id": "2", "text": "unjudged"}\n',
        "qrels/train.tsv": "query-id\tcorpus-id\tscore\n",
        "qrels/test.tsv": "query-id\tcorpus-id\tscore\n1\td1\t2\n",
    }, tmp_path, "someone")
    ds = load_dataset(tmp_path, "test")
    assert [(q.query_id, q.relevant) for q in ds.queries] == [("1", {"d1": 2})]


def test_add_typo():
    assert add_typo("vpn connection fails") == "vpn conncetion fails"
    assert add_typo("vpn off") == "vpn off"


# --- retrieval and fusion ---

def test_bm25_ranks_the_matching_document_first():
    corpus = {"1": {"title": "VPN down", "text": "vpn tunnel fails"},
              "2": {"title": "Printer", "text": "paper jam and vpn sticker"},
              "3": {"title": "Email", "text": "outlook"}}
    hits = InMemoryBM25(corpus).search("vpn", 10)
    assert [d for d, _ in hits] == ["1", "2"]


def test_rrf_scores():
    hits = rrf([[("a", 9), ("b", 8)], [("b", 0.1)]], 10, constant=60)
    assert hits[0] == ("b", pytest.approx(1 / 62 + 1 / 61))
    assert hits[1] == ("a", pytest.approx(1 / 61))


def test_rrf_weights():
    assert rrf([[("a", 1)], [("b", 1)]], 1, weights=[1, 3])[0][0] == "b"


def test_weighted_sum_normalises_each_list():
    hits = dict(weighted_sum([[("a", 100), ("b", 0)], [("b", -1), ("a", -3)]], 10, [0.3, 0.7]))
    assert hits == {"a": pytest.approx(0.3), "b": pytest.approx(0.7)}


# --- runner ---

class Fake:
    def __init__(self, order):
        self.order = order

    def search(self, query, k):
        return [(d, -i) for i, d in enumerate(self.order[:k])]


class FakeReranker:
    corpus = {"a": {}, "b": {}}

    def score(self, query, ids):
        return [0.0 for _ in ids]

    def prime(self, pairs):
        self.primed = list(pairs)

    def rerank(self, query, hits, k):
        return sorted(hits)[:k]


def make_runner(tmp_path):
    corpus = [{"doc_id": d, "text": d} for d in "ab"]
    ds = load_dataset(write(tmp_path, [{**GOOD, "relevant": {"a": 1}}], corpus))
    return Runner(ds.queries, lambda s: Fake(s["order"]), FakeReranker(), ks=(1, 3, 10))


def test_runner_end_to_end(tmp_path):
    runner = make_runner(tmp_path)
    source = {"type": "x", "order": ["b", "a"]}
    results = {
        "plain": runner.run("plain", {"sources": [source]}),
        "reranked": runner.run("reranked", {"sources": [source], "rerank_depth": 2}),
    }
    assert results["plain"]["metrics"]["mrr"] == 0.5
    assert results["reranked"]["metrics"]["mrr"] == 1
    assert "rerank_ms" in results["reranked"]["latency"]
    assert results["plain"]["rankings"] == {GOOD["query_id"]: ["b", "a"]}
    assert results["plain"]["metrics"]["micro_recall@1"] == 0
    assert results["reranked"]["metrics"]["micro_recall@1"] == 1
    report = {"meta": {"dataset": "d", "split": "dev", "queries": 1, "timestamp": "now",
                       "verified_by": ["tester"], "baseline": "plain"},
              "results": results, "comparison": compare(results, "plain", ["mrr"])}
    assert report["comparison"]["reranked"]["mrr"]["delta"] == 0.5
    assert "| reranked |" in to_markdown(report)


def test_rerank_depth_limits_candidates(tmp_path):
    res = make_runner(tmp_path).run("x", {"sources": [{"type": "x", "order": ["b", "a"]}], "rerank_depth": 1})
    assert res["metrics"]["hit_rate@10"] == 0


def test_several_sources_need_fusion(tmp_path):
    with pytest.raises(ValueError, match="fusion"):
        make_runner(tmp_path).run("x", {"sources": [{"type": "x", "order": ["a"]}, {"type": "x", "order": ["b"]}]})


def test_bootstrap():
    assert not bootstrap_delta([0, 1, 0, 1], [1, 0, 1, 0])["significant"]
    assert bootstrap_delta([1.0] * 20, [0.5] * 20)["significant"]


# --- diversity: MMR, aspects and context precision ---

VECTORS = {"a": [1.0, 0.0], "a2": [1.0, 0.0], "b": [0.0, 1.0]}


def unit_vectors(ids):
    return np.array([VECTORS[i] for i in ids])


def test_mmr_moves_a_near_copy_behind_something_new():
    hits = [("a", 1.0), ("a2", 0.9), ("b", 0.5)]
    assert [d for d, _ in mmr(hits, unit_vectors, 3, 0.5)] == ["a", "b", "a2"]


def test_mmr_without_diversity_keeps_the_order():
    hits = [("a", 1.0), ("a2", 0.9), ("b", 0.5)]
    assert [d for d, _ in mmr(hits, unit_vectors, 2, 1.0)] == ["a", "a2"]
    assert mmr([], unit_vectors, 3, 0.5) == []


def test_mmr_scores_fall_with_the_rank():
    scores = [s for _, s in mmr([("a", 1.0), ("a2", 0.9), ("b", 0.5)], unit_vectors, 3, 0.5)]
    assert scores == sorted(scores, reverse=True)


def test_mmr_rejects_a_bad_balance():
    with pytest.raises(ValueError):
        mmr([("a", 1.0)], unit_vectors, 3, 1.5)


def test_aspect_recall_counts_each_aspect_once():
    aspects = {"a": "x", "a2": "x", "b": "y"}
    assert m.aspect_recall_at_k(["a", "a2", "b"], aspects, 2) == 0.5
    assert m.aspect_recall_at_k(["a", "b", "a2"], aspects, 2) == 1


def test_context_precision_rewards_relevant_documents_near_the_top():
    assert m.context_precision_at_k(["a", "x", "b"], GRADES, 3) == pytest.approx((1 + 2 / 3) / 2)
    assert m.context_precision_at_k(["x", "a", "b"], GRADES, 3) == pytest.approx((1 / 2 + 2 / 3) / 2)
    assert m.context_precision_at_k(["x"], GRADES, 3) == 0


def test_aspects_must_belong_to_relevant_documents(tmp_path):
    assert load_dataset(write(tmp_path, [{**GOOD, "aspects": {"d1": "x"}}])).queries[0].aspects == {"d1": "x"}
    with pytest.raises(DatasetError, match="aspects"):
        load_dataset(write(tmp_path, [{**GOOD, "aspects": {"d2": "x"}}]))


def test_runner_applies_mmr_after_reranking_and_reports_aspects(tmp_path):
    corpus = [{"doc_id": d, "text": d} for d in VECTORS]
    broad = {**GOOD, "relevant": {"a": 1, "a2": 1, "b": 1}, "aspects": {"a": "x", "a2": "x", "b": "y"}}
    narrow = {**GOOD, "query_id": "q2", "relevant": {"a": 1}}
    ds = load_dataset(write(tmp_path, [broad, narrow], corpus))
    runner = Runner(ds.queries, lambda s: Fake(["b", "a2", "a"]), FakeReranker(), ks=(1, 2), vectors=unit_vectors)
    source = {"sources": [{"type": "x"}], "rerank_depth": 3}
    results = {"plain": runner.run("plain", source),
               "mmr": runner.run("mmr", {**source, "mmr": {"lambda": 0.3}})}
    assert results["plain"]["metrics"]["aspect_recall@2"] == 0.5  # the narrow question has no aspects and is left out
    assert results["mmr"]["metrics"]["aspect_recall@2"] == 1
    assert compare(results, "plain", ["aspect_recall@2"])["mmr"]["aspect_recall@2"]["delta"] == 0.5


def test_mmr_needs_vectors(tmp_path):
    with pytest.raises(ValueError, match="vectors"):
        make_runner(tmp_path).run("x", {"sources": [{"type": "x", "order": ["a"]}], "mmr": {"lambda": 0.5}})
