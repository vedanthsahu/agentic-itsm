"""Golden dataset format, validation and public-benchmark import.

A dataset is a directory with:
  corpus.jsonl  {"doc_id", "title", "text"}                (optional for live backends)
  queries.jsonl {"query_id", "query", "relevant": {doc_id: grade},
                 "split", "verified_by", "verified_at", "notes", "aspects": {doc_id: aspect},
                 "facts": [text], "reference"}

`aspects` is optional: for a question with several separate answers (such as three possible
causes), it names the one each relevant document gives. `facts` (texts, word for word as in the
documents) and `reference` (a correct answer) are optional too; `app_answers.py` uses them.

`verified_by` is mandatory: a query whose relevance nobody has checked is not ground
truth, and scoring against it would yield meaningless numbers.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


class DatasetError(ValueError):
    pass


@dataclass(frozen=True)
class GoldenQuery:
    query_id: str
    query: str
    relevant: Dict[str, int]
    verified_by: str
    split: str = "test"
    aspects: Optional[Dict[str, str]] = None
    facts: Optional[List[str]] = None
    reference: Optional[str] = None


@dataclass
class Dataset:
    name: str
    queries: List[GoldenQuery]
    corpus: Dict[str, dict] = field(default_factory=dict)


def _read_jsonl(path: Path):
    with path.open(encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if line.strip():
                try:
                    yield n, json.loads(line)
                except json.JSONDecodeError as e:
                    raise DatasetError(f"{path.name}:{n}: invalid JSON ({e.msg})") from e


def _parse_query(rec: dict, where: str) -> GoldenQuery:
    for key in ("query_id", "query", "verified_by"):
        if not isinstance(rec.get(key), str) or not rec[key].strip():
            raise DatasetError(f"{where}: '{key}' must be a non-empty string")
    rel = rec.get("relevant")
    if not isinstance(rel, dict) or not rel:
        raise DatasetError(f"{where}: 'relevant' must map at least one doc id to a grade")
    for doc, grade in rel.items():
        if isinstance(grade, bool) or not isinstance(grade, int) or grade < 0:
            raise DatasetError(f"{where}: grade for '{doc}' must be an integer >= 0")
    if not any(rel.values()):
        raise DatasetError(f"{where}: no document has a grade > 0")
    aspects = rec.get("aspects")
    if aspects is not None and not (isinstance(aspects, dict) and aspects and all(rel.get(d) for d in aspects)):
        raise DatasetError(f"{where}: 'aspects' must map relevant documents to an aspect")
    facts, reference = rec.get("facts"), rec.get("reference")
    if facts is not None and not (isinstance(facts, list) and facts and all(isinstance(f, str) and f.strip() for f in facts)):
        raise DatasetError(f"{where}: 'facts' must be a list of texts")
    if reference is not None and not (isinstance(reference, str) and reference.strip()):
        raise DatasetError(f"{where}: 'reference' must be a non-empty string")
    return GoldenQuery(rec["query_id"], rec["query"], rel, rec["verified_by"], rec.get("split", "test"), aspects,
                       facts, reference)


def load_dataset(path, split: Optional[str] = None, require_corpus: bool = True) -> Dataset:
    path = Path(path)
    corpus: Dict[str, dict] = {}
    if (path / "corpus.jsonl").exists():
        for n, rec in _read_jsonl(path / "corpus.jsonl"):
            doc_id = rec.get("doc_id")
            if not doc_id or doc_id in corpus:
                raise DatasetError(f"corpus.jsonl:{n}: missing or duplicate doc_id")
            corpus[doc_id] = {"title": rec.get("title", ""), "text": rec.get("text", "")}
    elif require_corpus:
        raise DatasetError(f"{path}: corpus.jsonl is missing")

    if not (path / "queries.jsonl").exists():
        raise DatasetError(f"{path}: queries.jsonl is missing")
    queries, seen = [], set()
    for n, rec in _read_jsonl(path / "queries.jsonl"):
        q = _parse_query(rec, f"queries.jsonl:{n}")
        if q.query_id in seen:
            raise DatasetError(f"queries.jsonl:{n}: duplicate query_id '{q.query_id}'")
        seen.add(q.query_id)
        missing = [d for d in q.relevant if corpus and d not in corpus]
        if missing:
            raise DatasetError(f"queries.jsonl:{n}: ids not in corpus: {missing[:3]}")
        if split is None or q.split == split:
            queries.append(q)
    if not queries:
        raise DatasetError(f"{path}: no queries" + (f" in split '{split}'" if split else ""))
    return Dataset(path.name, queries, corpus)


def add_typo(query: str) -> str:
    """Swap two middle letters of the longest word. Deterministic; used only for the
    robustness test (`run --typos`), whose results are labelled as perturbed."""
    word = max(re.findall(r"[^\W\d_]+", query), key=len, default="")
    mid = len(word) // 2
    if len(word) < 5:
        return query
    return query.replace(word, word[: mid - 1] + word[mid] + word[mid - 1] + word[mid + 1:], 1)


# --- Public benchmarks (human relevance judgements, not Agentic ITSM data) ---

_WEBMASTERS = "https://huggingface.co/datasets/mteb/cqadupstack-webmasters/resolve/main"
PUBLIC = {
    "scifact": {
        "zip": "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip",
        "verified_by": "SciFact annotators (public BEIR benchmark)",
    },
    "cqadupstack-webmasters": {
        "corpus.jsonl": f"{_WEBMASTERS}/corpus.jsonl",
        "queries.jsonl": f"{_WEBMASTERS}/queries.jsonl",
        "qrels/test.tsv": f"{_WEBMASTERS}/qrels/test.tsv",
        "verified_by": "StackExchange duplicate links (public BEIR benchmark)",
    },
}


def _hash_split(query_id: str) -> str:
    """Stable 50/50 split for benchmarks that ship only a test set."""
    return "dev" if int(hashlib.md5(query_id.encode()).hexdigest(), 16) % 2 else "test"


def convert_beir(files: Dict[str, str], out: Path, verified_by: str) -> None:
    """Convert BEIR-format file contents (relative path -> text) to our format."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "corpus.jsonl").open("w", encoding="utf-8") as fh:
        for line in filter(str.strip, files["corpus.jsonl"].split("\n")):
            d = json.loads(line)
            fh.write(json.dumps({"doc_id": d["_id"], "title": d.get("title", ""), "text": d["text"]}) + "\n")
    text = {}
    for line in filter(str.strip, files["queries.jsonl"].split("\n")):
        d = json.loads(line)
        text[d["_id"]] = d["text"]
    qrels = {n: c for n, c in files.items() if n.startswith("qrels/")}
    with (out / "queries.jsonl").open("w", encoding="utf-8") as fh:
        for name, content in sorted(qrels.items()):
            rel: Dict[str, Dict[str, int]] = {}
            for row in csv.DictReader(io.StringIO(content), delimiter="\t"):
                rel.setdefault(row["query-id"], {})[row["corpus-id"]] = int(row["score"])
            for qid, grades in rel.items():
                if not any(grades.values()):
                    continue
                split = Path(name).stem if len(qrels) > 1 else _hash_split(qid)
                fh.write(json.dumps({"query_id": qid, "query": text[qid], "relevant": grades,
                                     "split": split, "verified_by": verified_by}) + "\n")


def fetch_public(name: str, root) -> Path:
    spec, out = PUBLIC[name], Path(root) / name

    def get(url):
        with urllib.request.urlopen(url, timeout=120) as r:
            return r.read()

    if "zip" in spec:
        with zipfile.ZipFile(io.BytesIO(get(spec["zip"]))) as z:
            files = {n.split("/", 1)[1]: z.read(n).decode("utf-8")
                     for n in z.namelist() if n.endswith((".jsonl", ".tsv"))}
    else:
        files = {n: get(u).decode("utf-8") for n, u in spec.items() if n != "verified_by"}
    convert_beir(files, out, spec["verified_by"])
    return out
