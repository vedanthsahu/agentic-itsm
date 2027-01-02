# Testing

## Backend

Run from `backend/`: `python -m pytest tests -q`

| File | Covers |
|---|---|
| `tests/test_evaluation.py` | Metrics (hand-worked values and a comparison with scikit-learn), dataset validation, fusion, MMR, runner |
| `tests/test_answer_evaluation.py` | Faithfulness: splitting answers, the judges (with fake models) and the scores |
| `tests/test_app_answers.py` | Recording the app's own context and answers (with a fake LLM), and scoring them |
| `tests/test_evaluation_reports.py` | Score limits, and what a report was made with |
| `tests/test_demo_data.py` | The demo data; reading, creating and updating incidents through the ServiceNow stand-in; document search with the Milvus stand-in |
| `tests/test_logger_timing.py` | Timing of sync and async functions |
| `tests/test_snow_paging.py` | "Show more", and messages when incident search fails |
| `tests/test_outages.py` | Behaviour when Milvus, an agent or ServiceNow is down; readiness; guardrail settings |
| `tests/test_auto_incidents.py` | One ticket per repeated log message |
| `tests/test_upload.py` | File categories, files and pages without readable text, and what a failed upload leaves behind. Uses a stand-in for `unstructured` where it is not installed |
| `tests/test_login.py` | Which logins, websites and keys are accepted |
| `tests/test_person_from_login.py` | Endpoints work for the logged-in person, whatever the request says |
| `tests/test_voice_login.py` | Voice calls over a real connection: who may call, and when a call ends |
| `tests/test_app_start.py` | The whole API can be loaded, and no route answers without a login. Skipped if `atlassian` is not installed |
| `tests/test_orchestrator.py` | Routing of the multi-agent graph, with fake agents and a fake LLM |
| `tests/test_incident_query.py` | The default incident query and the optional exact-match boost |
| `tests/test_known_issues.py` | Reproductions of known bugs (`xfail`), and the current fallback behaviour of the reranker and LLM filter |

No services, network or API keys are needed. The routing test replaces `atlassian`, so that package may be missing.

- **xfail** means a known bug is still present. When you fix one, the test fails as "XPASS(strict)":
  delete the marker and keep the test.
- `graphdatabase/check_openai.py` is a manual script that calls OpenAI, not a test.

## Web client

Run from `frontend/client/`: `npm ci`, then `npm test` (needs Chrome).
- `voice-support.component.spec.ts`: message order, streamed playback, interruption, reconnecting and ending a call
- `auth.interceptor.spec.ts`: staying logged in after a reload, renewing the login, and logging out

`src/testing/providers.ts` holds the shared test set-up. Most other tests only check that a component can be created.

## Admin API

Run from `frontend/server/`: `npm ci`, then `npm test`. Covers settings, input checks, error messages, who may use
each route, cookies, passwords, login limits, reset codes and sessions; the other tests only check that a class can be created.

Limits and sessions must also work when requests arrive together, which only a real MongoDB can show. `login-sessions`
runs the whole API from login to logout. `access` tries every admin route as a visitor, a user, a tenant admin and a
super admin, and checks that nobody reaches another tenant. These tests are skipped unless `MONGO_TEST_URI` is set,
for example to `mongodb://localhost:27017`. They use a database of their own and delete it afterwards.

## Not covered

- Most API endpoints, file readers, the chunker, voice conversations, Graph RAG, Confluence, CloudWatch, Guardrails and ticket creation.
- Real Milvus, MongoDB, Neo4j, ServiceNow, Confluence, AWS or OpenAI behaviour. MongoDB and Elasticsearch were tried by hand on 2026-12-25.
- LLM steps: classification, query rewriting, keyword extraction and answer quality.
- Most behaviour of the web client, except login, profile, voice and uploads.
- No tests run automatically on GitHub.

## Search and answer quality

See `RETRIEVAL_EVALUATION.md` for results and `backend/evaluation/README.md` for the method.
