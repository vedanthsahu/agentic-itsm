# Demo data

Made-up ITSM data and stand-ins for ServiceNow and Milvus, so that the app and its evaluation can be tried without
accounts or servers. Nothing here comes from a real company. The API does not import this package.

| File | Contents |
|---|---|
| `scenarios.json` | 20 common IT problems, each with 3 causes, solutions, user questions, and a right and a wrong answer |
| `generator.py` | Turns the scenarios and a seed into incidents, help documents, questions and answers |
| `servicenow.py` | A web service with the ServiceNow endpoints the app calls |
| `milvus.py` | A replacement for the Milvus client, used inside a Python program. It is not a server. |

The same seed always gives the same data. Another seed changes the wording, places, dates and numbers, not the problems.

## ServiceNow stand-in

Run from `backend/`:

```bash
python -m demo_data serve --port 8099
```

Then set these in `.env` and start the app:

```
SERVICENOW_BASE_URL=http://127.0.0.1:8099
SERVICENOW_USERNAME=demo
SERVICENOW_PASSWORD=demo
```

- The app can read, create and update incidents. Changes are kept in memory and are gone after a restart.
- `GET /demo/incidents?count=10` returns new random incidents each time; add `seed=1` to repeat them.
- It listens on this computer only and has a well-known password. Do not make it reachable for others.
- Searching incidents in the app still needs Elasticsearch, which copies them from this service.

## Golden dataset

```bash
python -m demo_data write --out evaluation/golden/demo
```

Writes `corpus.jsonl`, `queries.jsonl` and `answers.jsonl` for the [evaluation package](../evaluation/README.md).
The saved copy in `evaluation/golden/demo/` uses seed 1. A test fails if it no longer matches the generator; run the
command again after changing the scenarios.
