# Setup

Written from the source on 2026-12-24. The API has not been started from this workspace, because the services below
were not available.

## Services

The API contacts MongoDB, Elasticsearch, ServiceNow and Confluence settings at start-up, and downloads the embedding
and reranking models on first use.

| Service | Settings | Needed for |
|---|---|---|
| OpenAI | `OPENAI_API_KEY` | All answers |
| MongoDB | `MONGO_DETAILS`, `DB_NAME` | Everything: users, roles, files, chat history |
| Milvus | `MILVUS_*` | Document search. The vector size must match `EMBEDDING_DIM` (384). |
| Elasticsearch 8 | `ES_HOST`, `ES_INDEX` | Incident search |
| ServiceNow | `SERVICENOW_*` | Incidents and tickets |
| Confluence | `CONFLUENCE_*` | Confluence search |
| AWS | IAM role or profile, `AWS_REGION` | CloudWatch logs, Bedrock Guardrails |
| Deepgram | `DEEPGRAM_API_KEY` | `/transcribe` and `/voice-search`. The live voice interface uses OpenAI. |
| Neo4j | `NEO4J_*`, `GRAPHRAG_API_KEY` | Graph questions only |

An earlier attempt to use Bedrock models from this AWS account was rejected with `Operation not allowed`. Guardrails
also run on Bedrock, so check that they work before relying on them. `SKIP_GUARDRAIL=true` turns them off locally.

## AI API

From `backend/`:

1. Copy `.env.example` to `.env` and fill it in. Git ignores `.env`.
2. `uv sync --locked`
3. `uv run uvicorn main:app --reload --port 8000`
4. Read the start-up log. `http://localhost:8000/health` always reports healthy, even when a service is down.

With Docker: fill in `.env`, then `docker compose up --build`.

- Compose starts only the API, not the databases. Inside the container, `localhost` is the container itself.
- Compose sends logs to AWS CloudWatch, so it needs AWS credentials. Remove its `logging` section for local use.
- Graph ingestion does not work in the image.

## Admin API and web client

From `frontend/`:

1. Copy `server/.env.example` to `server/.env` and fill it in. Also set `JWT_SECRET`: without it, the code uses a
   fixed, publicly readable value.
2. `npm run install:server`, then `npm run start:server` (port 3000)
3. `npm run install:client`, then `npm run start:client` (port 4200)

The client's API addresses are in `client/src/environments/`.

## Before production

- Add authentication to the AI API, and guards to the Admin API.
- Fix the missing access filters.
- Rotate the credentials that were exposed in an earlier copy.
- Keep secrets in a secrets manager. Allow only the exact frontend addresses in the CORS list in `main.py`.
- Make `/health` check its dependencies, and stop optional services from blocking start-up.
- Define backups, retention and restore steps for MongoDB, Milvus, Elasticsearch and Neo4j.
