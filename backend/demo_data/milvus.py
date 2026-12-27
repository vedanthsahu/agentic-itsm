"""A stand-in for the Milvus client: exact search over rows in memory, no server needed.

It is given to the app's own MilvusManager, so the app's search code runs unchanged. It
supports searching with the filters the app builds, and nothing else.
"""
from __future__ import annotations

import json
import re
from typing import Callable, List

import numpy as np

_CLAUSE = re.compile(r'(\w+) (==|in) ("(?:[^"\\]|\\.)*"|\[.*?\])')


def _parse_filter(expression: str) -> Callable[[dict], bool]:
    """`a == "x" and b in ["y", "z"]`. Anything else is an error: ignoring part of an
    access filter would return rows the user may not see."""
    if not expression.strip():
        return lambda row: True
    checks = []
    for clause in expression.strip().split(" and "):
        match = _CLAUSE.fullmatch(clause.strip())
        if not match:
            raise ValueError(f"filter not supported by the demo Milvus: {expression}")
        name, operator, value = match[1], match[2], json.loads(match[3])
        if (operator == "in") != isinstance(value, list):
            raise ValueError(f"filter not supported by the demo Milvus: {expression}")
        checks.append((name, value if operator == "in" else [value]))
    return lambda row: all(row.get(name) in allowed for name, allowed in checks)


class DemoMilvusClient:
    """`rows` hold a "vector" and any other fields."""

    def __init__(self, rows: List[dict]):
        self.rows = rows
        self.matrix = np.asarray([r["vector"] for r in rows], dtype=np.float32)

    async def search(self, collection_name, data, limit=10, filter="", output_fields=(), timeout=None):
        allowed = _parse_filter(filter)
        results = []
        for vector in data:
            distance = ((self.matrix - np.asarray(vector, dtype=np.float32)) ** 2).sum(axis=1)
            order = [i for i in np.argsort(distance, kind="stable") if allowed(self.rows[i])][:limit]
            results.append([{"id": int(i), "distance": float(distance[i]),
                             "entity": {f: self.rows[i][f] for f in output_fields if f in self.rows[i]}}
                            for i in order])
        return results
