"""Retrieval stages compared by the evaluator.

Every first-stage retriever has `search(query, k) -> [(doc_id, score)]`, best first.
Backends that need live services are imported lazily.
"""
from __future__ import annotations

import asyncio
import hashlib
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Sequence, Tuple

import numpy as np

Hits = List[Tuple[str, float]]


def doc_text(doc: dict) -> str:
    return f"{doc['title']}\n{doc['text']}".strip()


def _top(scores: Dict[str, float], k: int) -> Hits:
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:k]


class InMemoryBM25:
    """Okapi BM25 with Lucene's idf/k1/b. An offline stand-in when no Elasticsearch is
    available: one merged field, and no fuzziness."""

    def __init__(self, corpus: Dict[str, dict], k1=1.2, b=0.75):
        self.k1, self.b = k1, b
        self.postings: Dict[str, Dict[str, int]] = defaultdict(dict)
        self.length = {}
        for doc_id, doc in corpus.items():
            tokens = self.tokenize(doc_text(doc))
            self.length[doc_id] = len(tokens)
            for term, tf in Counter(tokens).items():
                self.postings[term][doc_id] = tf
        self.avg = sum(self.length.values()) / max(len(self.length), 1) or 1.0

    @staticmethod
    def tokenize(text: str) -> List[str]:
        return re.findall(r"\w+", text.lower())

    def search(self, query: str, k: int) -> Hits:
        scores: Dict[str, float] = defaultdict(float)
        n = len(self.length)
        for term in self.tokenize(query):
            docs = self.postings.get(term, {})
            idf = math.log(1 + (n - len(docs) + 0.5) / (len(docs) + 0.5))
            for d, tf in docs.items():
                norm = self.k1 * (1 - self.b + self.b * self.length[d] / self.avg)
                scores[d] += idf * tf / (tf + norm)
        return _top(scores, k)


class ElasticsearchBM25:
    """Real Elasticsearch, using the same query shape as `search_incidents`.

    title -> "Short Description", text -> "Description". Defaults replicate production;
    the keyword arguments are the knobs for controlled experiments.
    """

    PRODUCTION_FIELDS = ("Description", "Short Description", "Resolution Notes", "Category", "Subcategory")

    def __init__(self, url: str, index: str, fuzziness="AUTO", fields=PRODUCTION_FIELDS,
                 match_type="best_fields", exact_boost=None):
        from elasticsearch import Elasticsearch
        self.es = Elasticsearch(url, request_timeout=60)
        self.index, self.fuzziness = index, fuzziness
        self.fields, self.match_type = list(fields), match_type
        self.exact_boost = exact_boost

    def build(self, corpus: Dict[str, dict], analyzer: str = None) -> None:
        """Create the index. Refuses to touch an existing one, so it can never
        overwrite real incident data."""
        from elasticsearch.helpers import bulk
        if self.es.indices.exists(index=self.index):
            raise RuntimeError(f"index '{self.index}' already exists; refusing to modify it")
        mappings = None
        if analyzer:
            field = {"type": "text", "analyzer": analyzer}
            mappings = {"properties": {"Description": field, "Short Description": field}}
        # One shard is the Elasticsearch default; stated so that scores are reproducible.
        self.es.indices.create(index=self.index, mappings=mappings,
                               settings={"number_of_shards": 1, "number_of_replicas": 0})
        bulk(self.es, ({"_index": self.index, "_id": i,
                        "_source": {"Number": i, "Short Description": d["title"], "Description": d["text"]}}
                       for i, d in corpus.items()))
        self.es.indices.forcemerge(index=self.index, max_num_segments=1)
        self.es.indices.refresh(index=self.index)

    def search(self, query: str, k: int) -> Hits:
        exact = {"query": query, "fields": self.fields, "type": self.match_type}
        fuzzy = {**exact, "fuzziness": self.fuzziness}
        if self.fuzziness and self.exact_boost:
            # Exact matches dominate; fuzzy matches still rescue misspelt words.
            body = {"bool": {"should": [{"multi_match": {**exact, "boost": self.exact_boost}},
                                        {"multi_match": fuzzy}]}}
        else:
            body = {"multi_match": fuzzy if self.fuzziness else exact}
        res = self.es.search(index=self.index, query=body, size=k, source=False)
        return [(h["_id"], h["_score"]) for h in res["hits"]["hits"]]


class DenseFlat:
    """The production embedding model with exact L2 search, which is what the Milvus
    collection approximates (metric_type="L2"). Needs no Milvus server."""

    def __init__(self, corpus: Dict[str, dict], cache_dir=None):
        from config import config
        from services.embedding_service import get_retrieval_model
        self.model = get_retrieval_model()
        self.ids = list(corpus)
        texts = [doc_text(corpus[i]) for i in self.ids]
        cache = None
        if cache_dir:
            digest = hashlib.sha256(config.EMBEDDING_MODEL.encode())
            for i, t in zip(self.ids, texts):
                digest.update(f"\0{i}\0{t}".encode())
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            cache = Path(cache_dir) / f"emb_{digest.hexdigest()[:20]}.npy"
        if cache and cache.exists():
            self.matrix = np.load(cache)
        else:
            self.matrix = np.asarray(self.model.encode(texts, batch_size=64, show_progress_bar=False), dtype=np.float32)
            if cache:
                np.save(cache, self.matrix)
        self.sq = (self.matrix**2).sum(axis=1)
        self.position = {doc_id: n for n, doc_id in enumerate(self.ids)}

    def vectors(self, ids: Sequence[str]) -> np.ndarray:
        """Embeddings with length 1, so that a dot product is the cosine similarity."""
        rows = self.matrix[[self.position[i] for i in ids]]
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)

    def search(self, query: str, k: int) -> Hits:
        q = np.asarray(self.model.encode(query, convert_to_tensor=False, show_progress_bar=False))
        dist = self.sq - 2 * (self.matrix @ q) + (q**2).sum()
        order = np.argsort(dist, kind="stable")[:k]
        return [(self.ids[i], -float(dist[i])) for i in order]


class ProductionIncidentSearch:
    """Calls services.elastic_incident_service.search_incidents unmodified (ES_HOST and
    ES_INDEX come from the environment). Document id = the incident "Number"."""

    def search(self, query: str, k: int) -> Hits:
        from services.elastic_incident_service import search_incidents
        res = search_incidents(query)
        if isinstance(res, dict):
            if res.get("status") == "no_results":
                return []
            raise RuntimeError(f"search_incidents failed: {res.get('error', res)}")
        ids = [r.get("Number") or r.get("number") for r in res[:k]]
        # The service discards _score, so only the rank is available.
        return [(i, 1.0 / rank) for rank, i in enumerate(ids, 1)]


class ProductionMilvusSearch:
    """Queries the live Milvus collection through the production manager. Document id =
    "<file_id>:<chunk_index>". Pass the same filter the API would build. Note that
    connecting creates the collection if it does not exist (production behaviour)."""

    def __init__(self, filter_expression: str = ""):
        self.filter = filter_expression
        self.loop = asyncio.new_event_loop()

    def search(self, query: str, k: int) -> Hits:
        from services.embedding_service import get_retrieval_model
        from services.milvus_service import get_milvus_manager
        vec = get_retrieval_model().encode(query, convert_to_tensor=False)

        async def run():
            manager = await get_milvus_manager()
            # The production search swallows errors and returns []; check that the
            # collection answers so an outage cannot be scored as "nothing relevant".
            await manager.client.get_collection_stats(collection_name=manager.COLLECTION_NAME)
            return await manager.search_similar_vectors(vec, k, self.filter)

        docs = self.loop.run_until_complete(run())
        return [(f"{d['file_id']}:{d['chunk_index']}", -float(d["distance"])) for d in docs]


def use_demo_milvus(corpus: Dict[str, dict], dense) -> None:
    """Make the app search `corpus` in memory instead of a Milvus server, for the rest of this process."""
    from demo_data.milvus import DemoMilvusClient
    from services import milvus_service
    manager = milvus_service.MilvusManager()
    manager.client = DemoMilvusClient([
        {"vector": vector, "text": doc_text(corpus[i]), "file_id": i, "chunk_index": 0,
         "filename": corpus[i]["title"]}
        for i, vector in zip(dense.ids, dense.matrix)])
    milvus_service._milvus_manager_instance = manager


class AppDocumentSearch:
    """Calls services.rag_service.retrieve_documents (search, then reranking) unmodified. Only
    the Milvus server is replaced, by `demo_data.milvus`. Returns RERANK_TOP_K documents."""

    def __init__(self, corpus: Dict[str, dict], dense: DenseFlat):
        use_demo_milvus(corpus, dense)
        self.loop = asyncio.new_event_loop()

    def search(self, query: str, k: int) -> Hits:
        from services.rag_service import retrieve_documents
        docs = self.loop.run_until_complete(retrieve_documents(query, ""))
        if any("rerank_score" not in d for d in docs):
            raise RuntimeError("reranking failed; the app would have hidden this")
        return [(d["file_id"], d["rerank_score"]) for d in docs[:k]]


# --- Diversity ---

def mmr(hits: Hits, vectors: Callable[[Sequence[str]], np.ndarray], k: int, balance: float) -> Hits:
    """Maximal marginal relevance: repeatedly take the document with the highest
    balance * relevance - (1 - balance) * similarity to the closest document already taken.

    Relevance is the score of the previous stage scaled to 0..1, similarity the cosine of
    the embeddings. Balance 1 keeps the order; lower values avoid near-copies."""
    if not 0 <= balance <= 1:
        raise ValueError("the MMR balance (lambda) must be between 0 and 1")
    if not hits:
        return []
    scores = np.array([s for _, s in hits], dtype=float)
    span = scores.max() - scores.min()
    relevance = (scores - scores.min()) / span if span else np.ones(len(hits))
    unit = vectors([d for d, _ in hits])
    similarity = unit @ unit.T
    left, taken = list(range(len(hits))), []
    while left and len(taken) < k:
        best = max(left, key=lambda i: (balance * relevance[i] - (1 - balance)
                                        * (similarity[i, taken].max() if taken else 0.0), -i))
        left.remove(best)
        taken.append(best)
    # The marginal scores do not always fall, so the rank is returned as the score.
    return [(hits[i][0], 1.0 / rank) for rank, i in enumerate(taken, 1)]


# --- Fusion ---

def rrf(lists: Sequence[Hits], k: int, constant: int = 60, weights: Sequence[float] = None) -> Hits:
    """Reciprocal rank fusion: sum of weight / (constant + rank)."""
    weights = weights or [1.0] * len(lists)
    scores: Dict[str, float] = defaultdict(float)
    for w, hits in zip(weights, lists):
        for rank, (doc, _) in enumerate(hits, 1):
            scores[doc] += w / (constant + rank)
    return _top(scores, k)


def weighted_sum(lists: Sequence[Hits], k: int, weights: Sequence[float]) -> Hits:
    """Min-max normalise each list, then add the weighted scores. A document missing
    from a list gets 0 there."""
    scores: Dict[str, float] = defaultdict(float)
    for w, hits in zip(weights, lists):
        if not hits:
            continue
        values = [s for _, s in hits]
        low, span = min(values), max(values) - min(values)
        for doc, s in hits:
            scores[doc] += w * ((s - low) / span if span else 1.0)
    return _top(scores, k)


class CrossEncoderReranker:
    """The production cross-encoder. It is called directly, not through
    `rerank_documents`, because that function hides failures by returning the original
    order, which would be scored as if reranking had run."""

    def __init__(self, corpus: Dict[str, dict]):
        from services.reranker_service import get_reranker
        self.model, self.corpus = get_reranker(), corpus
        self.cache: Dict[Tuple[str, str], float] = {}

    def score(self, query: str, ids: Iterable[str]) -> List[float]:
        return [float(s) for s in self.model.predict(
            [(query, doc_text(self.corpus[i])) for i in ids], show_progress_bar=False)]

    def prime(self, pairs: Iterable[Tuple[str, str]]) -> None:
        """Score many (query, doc_id) pairs at once. The model batches them by length, so
        this is much faster than one query at a time and gives the same scores."""
        todo = [p for p in dict.fromkeys(pairs) if p not in self.cache]
        if todo:
            scores = self.model.predict([(q, doc_text(self.corpus[d])) for q, d in todo], show_progress_bar=False)
            self.cache.update(zip(todo, map(float, scores)))

    def rerank(self, query: str, hits: Hits, k: int) -> Hits:
        ids = [d for d, _ in hits]
        todo = [d for d in ids if (query, d) not in self.cache]
        if todo:
            self.cache.update({(query, d): s for d, s in zip(todo, self.score(query, todo))})
        return _top({d: self.cache[(query, d)] for d in ids}, k)
