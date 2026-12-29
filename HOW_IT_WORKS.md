# How it works

An introduction for new developers, based on `main` at commit `b1aa745`. The full reference, with every endpoint and data store,
is [ARCHITECTURE.md](https://github.com/vedanthsahu/agentic-itsm/blob/main/docs/engineering/ARCHITECTURE.md).

## The three parts

| Part | Folder | Job |
|---|---|---|
| Web client (Angular) | `frontend/client/` | Chat, voice, uploads and admin pages |
| Admin API (NestJS) | `frontend/server/` | Login, users, tenants, roles and document categories |
| AI API (FastAPI, LangGraph) | `backend/` | Search, answers, uploads, voice and tickets |

The web client reaches both APIs through its own address: the admin API under `/api` and the AI API under `/ai`. The admin API logs
people in, and the AI API checks that login. Both use MongoDB.

## Where answers come from

| Source | Good for | How it is searched |
|---|---|---|
| Uploaded documents | "How do I...?" | By meaning, in Milvus |
| ServiceNow incidents | "Has this happened before?" | By keywords, in an Elasticsearch copy refreshed every 60 minutes. A ticket number goes straight to ServiceNow |
| Confluence | Internal guides | Confluence's own search, with phrases written by the AI model |
| CloudWatch logs | "What happened in the last hour?" | Live log queries, for now on two fixed log groups |
| Knowledge graph | "What is connected to what?" | Neo4j, only through its own endpoint |

## One question, start to finish

This is `POST /query`, which combines the first four sources. The web client does not use it yet: its chat pages call the
endpoint for one source, such as `/ask` for documents.

```mermaid
flowchart TD
    Q[Question] --> G1[Safety check]
    G1 --> R[Rewrite using the chat history]
    R --> C{Classify}
    C -->|Greeting| H[Fixed reply]
    C -->|Clear product question| S[Chosen sources]
    C -->|Anything else| A[All four sources]
    S --> W[Write one answer]
    A --> W
    W --> G2[Safety check]
    H --> G2
    G2 --> U[Answer]
```

1. **Rewrite.** "What about the second one?" becomes a complete question, so that search has something to find.
2. **Classify.** The AI model names the type of question, its confidence and the useful sources.
3. **Search.** The sources run at the same time. One that keeps failing is skipped.
4. **Write.** The AI model writes one answer from the results.

The code is in `backend/services/orchestration_service.py`.

## How a document becomes searchable

The text is extracted, cut into pieces of about 1000 characters with 200 characters of overlap, turned into vectors and stored in
Milvus. For a question, Milvus returns the 20 nearest pieces. A second, slower model picks the best 3 for the answer.

## How a log becomes a ticket

An error log sent to `/cloudwatchlogs-ingest` is used to find similar incidents, Confluence pages and documents. The AI model
drafts an incident and the API creates it in ServiceNow. Nobody reviews it first, so check these tickets before relying on them.

## Why it is built this way

| Choice | Benefit | Cost |
|---|---|---|
| Classify before searching | Greetings and clear questions avoid needless searches | An extra AI call for every message |
| Search sources at the same time | The wait depends on the slowest source, not the sum | Results must be combined, not overwritten (`raw_docs`) |
| Skip a source that fails | One outage does not stop the answer | The answer may lack that source's information |
| Simple rules before the AI in incident chat | "Show more" and open ticket forms need no classification call | The word list is kept by hand |
| Hidden "show more" state in the chat history | No extra database | A change to the answer format can break it |
| Separate history for each kind of chat | Each chat is easier to follow and debug | Context does not carry over between them |
| Overlap between document pieces | A sentence at a cut is less likely to be lost | More storage |
| Graph questions kept separate | They can be tried without affecting the main chat | They never improve normal answers |

Most of these choices came with the original code, so the reasons are inferred from how it works.

## Where to look first

| To change | Start in |
|---|---|
| Choice of sources and the combined answer | `backend/services/orchestration_service.py` |
| Document answers | `backend/services/rag_service.py` |
| Incident chat and ticket flow | `backend/services/rag_snow_service_live.py` |
| Uploads | `backend/api/upload.py`, `backend/utils/text_chunker.py` |
| Tickets from logs | `backend/cloudwatch_utils/` |
| Settings | `backend/config.py`, `backend/.env.example` |
| Search measurements | `backend/evaluation/` |
