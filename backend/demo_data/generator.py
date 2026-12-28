"""Made-up ITSM data: incidents, help documents, questions with known answers, and labelled answers.

Everything follows from `scenarios.json` (40 problems with 3 causes each) and a seed. The
labels are known because the text is generated from them, so nobody has to judge relevance.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import List

VERIFIED_BY = "demo_data generator (synthetic, labels known from generation)"
SCENARIOS = json.loads(Path(__file__).with_name("scenarios.json").read_text(encoding="utf-8"))

SITES = ["Berlin", "Lisbon", "Oslo", "Toronto", "Nairobi", "Osaka", "Quito", "Perth"]
OPENINGS = ["Reported by phone.", "Reported on the portal.", "Reported by e-mail.", "Walk-in at the service desk."]
NOISE = ["User asks for a call back.", "Several colleagues noticed it too.", "Started this week.",
         "User needs this for a customer meeting.", "A restart did not help.", "No recent changes known."]
ROUTINE = ["Request for a new {item}", "Return of a {item}", "Question about the delivery date of a {item}",
           "Move a {item} to another desk", "Order a spare {item}"]
ITEMS = ["laptop", "monitor", "headset", "docking station", "printer cartridge", "company phone", "keyboard",
         "network cable", "software licence", "backup drive"]
INVENTED = ["The issue also affected the finance archive.", "A security audit was booked for next quarter.",
            "The vendor offered a refund for the outage.", "All users in the region were informed by letter.",
            "The legal department approved this change.", "The same fault occurred twice last summer."]


@dataclass
class DemoData:
    incidents: List[dict]  # with the field names the ServiceNow endpoint uses
    documents: List[dict]  # help document parts: file_id, filename, chunk_index, title, text
    queries: List[dict]    # golden questions, see evaluation/dataset.py
    answers: List[dict]    # answers with a label for every claim, see evaluation/answers.py

    @property
    def corpus(self) -> List[dict]:
        docs = [{"doc_id": f"{d['file_id']}:{d['chunk_index']}", "title": d["title"], "text": d["text"]}
                for d in self.documents]
        return docs + [{"doc_id": i["Number"], "title": i["Short Description"],
                        "text": f"{i['Description']}\nResolution: {i['Resolution Notes']}"} for i in self.incidents]


def _incident(rng: random.Random, number: int, title: str, category: str, subcategory: str,
              details: str, resolution: str) -> dict:
    opened = datetime(2026, 1, 5, 8) + timedelta(minutes=rng.randrange(300 * 24 * 60))
    return {
        "Number": f"INC{number:07d}",
        "Short Description": title,
        "Description": " ".join(filter(None, [rng.choice(OPENINGS), details, rng.choice(NOISE)])),
        "Resolution Notes": resolution,
        "Category": category,
        "Subcategory": subcategory,
        "State": "Closed",
        "Priority": rng.choice(["2 - High", "3 - Moderate", "4 - Low"]),
        "Opened": opened.isoformat(sep=" "),
        "Closed": (opened + timedelta(minutes=rng.randrange(30, 5 * 24 * 60))).isoformat(sep=" "),
    }


def _scenario_incident(rng, number, scenario, cause) -> dict:
    return _incident(rng, number, f"{rng.choice(scenario['symptoms'])} - {rng.choice(SITES)}",
                     scenario["category"], scenario["subcategory"], f"{cause['sign']}.",
                     f"{cause['cause']}. {cause['fix']}.")


def _routine_incident(rng, number) -> dict:
    title = rng.choice(ROUTINE).format(item=rng.choice(ITEMS))
    return _incident(rng, number, f"{title} - {rng.choice(SITES)}", "Request", "Equipment", "",
                     "Handled by the equipment team.")


def random_incidents(count: int, seed: int = None, first_number: int = 5000001) -> List[dict]:
    """Any number of further incidents; without a seed they differ on every call."""
    rng = random.Random(seed)
    out = []
    for number in range(first_number, first_number + count):
        if rng.random() < 0.2:
            out.append(_routine_incident(rng, number))
        else:
            scenario = rng.choice(SCENARIOS)
            out.append(_scenario_incident(rng, number, scenario, rng.choice(scenario["causes"])))
    return out


def _claims(text: str, kind: str) -> List[dict]:
    from evaluation.answers import split_claims
    return [{"text": c, "supported": kind == "correct", "kind": kind} for c in split_claims(text)]


def generate(seed: int = 1, incidents_per_cause: int = 3, routine: int = 60) -> DemoData:
    rng = random.Random(seed)
    data = DemoData([], [], [], [])
    total = len(SCENARIOS) * 3 * incidents_per_cause + routine
    numbers = iter(rng.sample(range(10001, 10001 + 10 * total), total))

    for index, scenario in enumerate(SCENARIOS):
        sid, file_id = scenario["id"], f"KB{index + 1:04d}"
        # Whole problems go to one split, so settings are never tuned on a problem they are tested on.
        common = {"split": "dev" if index % 2 == 0 else "test", "verified_by": VERIFIED_BY}
        relevant, aspects, narrow = {}, {}, []
        for part, cause in enumerate(scenario["causes"]):
            aspect, chunk = f"{sid}-{part + 1}", f"{file_id}:{part}"
            data.documents.append({
                "file_id": file_id, "filename": f"{scenario['service']} guide.pdf", "chunk_index": part,
                "title": f"{scenario['service']} guide, part {part + 1}",
                "text": f"Problem: {scenario['symptoms'][part]}. Sign: {cause['sign']}. "
                        f"Cause: {cause['cause']}. Solution: {cause['fix']}."})
            incidents = [_scenario_incident(rng, next(numbers), scenario, cause) for _ in range(incidents_per_cause)]
            data.incidents += incidents
            ids = [chunk] + [i["Number"] for i in incidents]
            relevant.update({d: 2 if d == chunk else 1 for d in ids})
            aspects.update({d: aspect for d in ids})
            query = {"query_id": f"{sid}-cause-{part + 1}", "query": cause["question"],
                     "relevant": {d: 2 for d in ids},
                     "facts": [cause["fix"]], "reference": cause["correct"], **common}
            narrow.append(query)

            first, *_ = correct = _claims(cause["correct"], "correct")
            for name, claims in (
                ("correct", correct),
                ("wrong", [first] + _claims(cause["wrong"], "wrong")),
                ("invented", correct + _claims(rng.choice(INVENTED), "invented")),
            ):
                data.answers.append({"answer_id": f"{query['query_id']}-{name}", "query_id": query["query_id"],
                                     "query": query["query"], "contexts": ids[:2], "claims": claims,
                                     "split": common["split"]})
        for n, question in enumerate(scenario["questions"], 1):
            data.queries.append({"query_id": f"{sid}-broad-{n}", "query": question, "relevant": relevant,
                                 "aspects": aspects, "facts": [c["fix"] for c in scenario["causes"]], **common})
        data.queries += narrow

    data.incidents += [_routine_incident(rng, next(numbers)) for _ in range(routine)]
    rng.shuffle(data.incidents)
    return data


def write_dataset(data: DemoData, out) -> None:
    """Write corpus.jsonl, queries.jsonl and answers.jsonl, the format of the evaluation package."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name in ("corpus", "queries", "answers"):
        lines = [json.dumps(rec, ensure_ascii=False) + "\n" for rec in getattr(data, name)]
        (out / f"{name}.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
