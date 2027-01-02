# System architecture

Last verified against source: 2026-12-24, by reading the code. No live service was contacted.
Paths are relative to the repository root.

## Components

| Component | Location | Role |
|---|---|---|
| AI API | `backend/` | FastAPI, Python 3.12: retrieval, answers, uploads, voice, ServiceNow, CloudWatch |
| Admin API | `frontend/server/` | NestJS 10: login, sessions, users, tenants, roles, permissions, categories |
| Web client | `frontend/client/` | Angular 18 and PrimeNG. Reaches the admin API at `/api` and the AI API at `/ai`, both through a proxy (AD-12, AD-13) |
| Prototypes | `experiments/` | Not used by the product |

External services: MongoDB, Milvus, Elasticsearch, Neo4j, ServiceNow, Confluence, AWS (CloudWatch Logs,
Bedrock Guardrails), OpenAI, Deepgram. Both APIs use MongoDB. S3 upload is commented out in `api/upload.py`.

## Request paths

| Endpoint | Retrieval | Ranking | Access filter |
|---|---|---|---|
| `POST /query` | Up to four agents in parallel, see below | Per agent; none across agents | Documents only: tenant and permitted files |
| `POST /query/raw` | ServiceNow, Confluence and documents | As `/query` | Incomplete |
| `POST /ask` | Milvus dense | Cross-encoder, top 20 to top 3 | Tenant and permitted files |
| `POST /asksnowoffline` | Milvus dense, CSV/Excel only | Cross-encoder, top 20 to top 3 | Incomplete |
| `POST /asksnowlive` | Elasticsearch BM25, top 10 | LLM filter: selects, does not rank | None |
| `POST /confluence-api` | Confluence CQL, top 10 | Cross-encoder, top 3 | None |
| `POST /ask_graph` | Neo4j vector index over entities | Entity similarity, then graph neighbours | None |
| `POST /query-logs-cloudwatch` | CloudWatch Logs Insights | None | None |
| `POST /voice-search` | As `/ask` | As `/ask` | Incomplete |
| Socket.IO voice (`api/listen.py`) | As `/ask` | As `/ask` | Tenant only |

**There is no hybrid retrieval, no score fusion and no LLM reranking in the code.** BM25 covers only incidents
and dense search covers only uploaded files. `/query` combines finished answers from several sources; it does
not merge ranked results.

Every endpoint needs a login, except `/`, `/health` and `/health/ready`. The two `/cloudwatchlogs-*` endpoints need a key instead
(AD-13). "Access filter" says which data a logged-in person gets.

The web client in this repository calls `/ask`, `/asksnowlive`, `/asksnowoffline` and `/ask_graph`. It does not call `/query`.

### Multi-agent chat: `/query` (`services/orchestration_service.py`)

1. AWS Bedrock Guardrails checks the question. Blocked or masked input ends the request.
2. The LLM rewrites the question using the chat history.
3. The LLM classifies it (`greeting`, `general_query`, `product_query`), gives a confidence, and names target agents.
4. A `product_query` above 0.75 confidence goes to the named agents. Everything else except greetings goes to all four.
5. The agents run in parallel. An agent that fails is skipped.

   | Agent | Source |
   |---|---|
   | `servicenow` | The `/asksnowlive` flow |
   | `confluence` | LLM-generated CQL phrases in one fixed space, 10 pages, cross-encoder to 3, text cut at 4000 characters |
   | `milvus` | Document search and answer (`services/query_service.py`) |
   | `cloudwatch` | Last hour of two fixed log groups that belong to this product |

6. The LLM writes one HTML answer from the agents' outputs.
7. Guardrails checks the answer. Both checks can be turned off by request header.

`node_clarifier` exists in the code but is disabled.

### Automatic incidents: `/cloudwatchlogs-ingest`

A log message is turned into a query. Similar incidents, Confluence pages and documents are fetched, the LLM drafts
an incident, and the API creates it in ServiceNow without human review. It also writes to `incidents` and `notifications`.

### Documents: `/ask` (`services/rag_service.py`)

1. The LLM classifies the question as `greeting`, `troubleshooting` or `info_retrieval`.
2. Unless it is a greeting, the LLM rewrites it using the last 10 messages.
3. `all-MiniLM-L6-v2` embeds the rewritten query (384 dimensions; input is cut at 256 tokens).
4. Milvus returns the 20 nearest chunks (L2 distance) that pass the access filter.
5. `cross-encoder/ms-marco-MiniLM-L-12-v2` reranks them and keeps 3.
6. The LLM answers from those 3 chunks. For PDFs it can also use page images and linked pages
   (`services/page_metadata_service.py`, `services/page_content_service.py`).

`/asksnowoffline` works the same way but has only `greeting` and `info_retrieval`.

### Incidents: `/asksnowlive` (`services/rag_snow_service_live.py`)

1. Rules run first: a ticket just created, an active ticket flow, or a "show more" request.
   Otherwise the LLM classifies the intent and gives a confidence.
2. An `ambiguous` result becomes `info_retrieval` if the LLM can extract keywords. If not, the bot asks for details.
3. A query like `INC123` goes straight to the ServiceNow API.
4. Any other query is reduced to keywords and sent to Elasticsearch: `multi_match` over Description,
   Short Description, Resolution Notes, Category and Subcategory, with `fuzziness: AUTO`, top 10.
   Setting `ES_EXACT_MATCH_BOOST` adds weight for exact words. It is off by default.
5. The LLM drops unrelated incidents. BM25 order is kept.
6. The results are cached and shown 3 at a time. The cache travels in a hidden HTML comment in the chat history.

### Thresholds and fallbacks

| Situation | Behaviour |
|---|---|
| Retrieval score | No minimum anywhere: weak matches still reach the LLM |
| Classifier confidence below 0.65, or third turn onward | Offers to create a ticket. Does not affect retrieval. |
| `/query` classifier confidence 0.75 or less, or unknown label | Asks all four agents |
| An agent of `/query` fails | Tried up to three times, then skipped |
| Confluence search fails | Returns nothing; `/query` continues without it |
| Reranker fails | Returns the first 3 results in the original order |
| LLM filter fails or selects nothing | Returns all incidents |
| Milvus search fails | HTTP 503. `/query` continues with its other sources (AD-9) |
| Elasticsearch fails | "Failed to retrieve incident data." |
| Nothing found | A fixed or generated "not enough information" answer |

## Ingestion

- **Files** (`api/upload.py`): GridFS, text extraction, chunking, embedding, Milvus. Chunks are 1000
  characters with 200 overlap. CSV rows become one chunk each. A file without readable text, such as a scan, is
  refused with a reason and not kept. If only some PDF pages are pictures, the file is accepted and the answer
  contains a `warning` with their numbers. There is no OCR yet.
- **Incidents** (`services/elastic_incident_service.py`): fetched from ServiceNow and indexed at
  API start-up, then every 60 minutes (`INCIDENT_REFRESH_MINUTES`).
- **Graph** (`services/graphrag_pipeline.py`): scrape a URL, run GraphRAG indexing, load the result into Neo4j.

## Data stores

| Store | Name | Contents |
|---|---|---|
| MongoDB | `docs.files`, `docs.chunks` | Uploaded files (GridFS) with `tenant_id`, `category`, `email_id` |
| MongoDB | `conversations` | One document per session. `conversation.<mode>` is a list of chats, each a list of turns, including feedback. |
| MongoDB | `users`, `roles` | Written by the Admin API; read by the AI API for logins and access filters |
| MongoDB | `access_policies` | Read only by `/asksnowoffline`; nothing in this repository writes it |
| MongoDB | `configurations` | ServiceNow category list for the ticket form |
| MongoDB | `docs.page_metadata`, `docs.page_texts` | Links, images and text per PDF page |
| MongoDB | `incidents`, `notifications` | Incidents created from CloudWatch logs |
| MongoDB | `docs_embeddings` | Legacy. Nothing writes it any more, but it is still loaded into Milvus. |
| MongoDB | `incident_log_claims` | Log messages that already have a ticket, to avoid duplicates (AD-10) |
| MongoDB | `login_attempts` | Counters for login and password reset limits, removed automatically (AD-11) |
| MongoDB | `sessions` | One document per login, with hashes of its tokens. Also read by the AI API. Removed automatically after 7 days (AD-12) |
| MongoDB | `category`, `models`, plus permissions and tenants | Admin API schemas |
| Milvus | `itsm_documents` | `id`, 384-dimension `vector` (L2), and dynamic fields: `text`, `filename`, `file_id`, `chunk_index`, `tenant_id`, `category`, `mongo_id`, `page_number`, `linked_page_ids`, `covered_pages` |
| Elasticsearch | `snow_incidents` | Incident JSON with automatic mapping. ID = incident number. |
| Neo4j | GraphRAG output | `__Entity__`, `__Chunk__`, `__Community__` and their relationships |

## Module map (AI API, `backend/`)

| Path | Responsibility |
|---|---|
| `main.py` | App setup. Start-up connects MongoDB, indexes incidents and loads the models. |
| `api/` | Endpoints and access filters |
| `utils/login.py` | Login check in front of all endpoints (AD-13) |
| `services/` | Orchestrator, retrieval, reranking, agents, ingestion |
| `cloudwatch_utils/` | CloudWatch queries, log analysis, automatic incidents |
| `graphdatabase/` | GraphRAG settings and manual scripts |
| `notebooks/` | Manual Milvus maintenance; connects to a real server |
| `utils/` | LLM, Confluence and Guardrails clients, MongoDB, chat history, file readers, chunker |
| `logger.py` | Logging, and the timing decorator `log_execution_time` |
| `evaluation/`, `tests/` | Offline retrieval evaluation and tests; not used by the API |

Not used by the running app: `utils/s3_utils.py` (its call is commented out) and the scripts in `graphdatabase/`.

## Monitoring

- `log_execution_time` writes durations to `logs/` and the console. Until 2026-12-24 it logged about
  0 s for every async function; ignore older timings.
- `/health/ready` reports whether MongoDB, Milvus and Elasticsearch answer. `/health` only shows that the API runs.
- Answer time is stored with each chat turn as `res_processing_time`. That value was always correct.
- LangSmith settings exist in `config.py`. Whether traces arrive was not checked. There are no metrics or dashboards.

## Deployment

There is no deployment workflow yet. `backend/Dockerfile` and `backend/docker-compose.yml` build and start the AI API.
