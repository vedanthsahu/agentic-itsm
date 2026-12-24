# Testing

## Backend

Run from `backend/`: `python -m pytest tests -q`

| File | Covers |
|---|---|
| `tests/test_evaluation.py` | Metrics (hand-worked values and a comparison with scikit-learn), dataset validation, fusion, runner |
| `tests/test_logger_timing.py` | Timing of sync and async functions |
| `tests/test_snow_paging.py` | "Show more" detection in incident chat |
| `tests/test_orchestrator.py` | Routing of the multi-agent graph, with fake agents and a fake LLM |
| `tests/test_incident_query.py` | The default incident query and the optional exact-match boost |
| `tests/test_known_issues.py` | Reproductions of known bugs (`xfail`), and the current fallback behaviour of the reranker and LLM filter |

No services, network or API keys are needed. The routing test replaces `atlassian`, so that package may be missing.

- **xfail** means a known bug is still present. When you fix one, the test fails as "XPASS(strict)":
  delete the marker and keep the test.
- `graphdatabase/check_openai.py` is a manual script that calls OpenAI, not a test.

## Web client

Run from `frontend/client/`: `npm ci`, then `npm test` (needs Chrome).
`voice-support.component.spec.ts` covers message order, streamed playback, interruption, reconnecting and ending a call.

## Not covered

- API endpoints, uploads, file readers, the chunker, voice, Graph RAG, Confluence, CloudWatch, Guardrails and ticket creation.
- Real Milvus, MongoDB, Neo4j, ServiceNow, Confluence, AWS or OpenAI behaviour.
- LLM steps: classification, query rewriting, keyword extraction and answer quality.
- The web client, except the voice page. Most of its generated tests fail.
- No tests run automatically on GitHub.

## Retrieval quality

See `RETRIEVAL_EVALUATION.md` for results and `backend/evaluation/README.md` for the method.
