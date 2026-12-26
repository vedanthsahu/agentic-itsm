# Setup

Last updated: 2026-12-25.

On 2026-12-25 both APIs were started on Windows with real MongoDB and Elasticsearch and fake OpenAI and ServiceNow servers.
The Compose file for the databases has not been run, because Docker is not installed there.

## Services

With Docker, start the databases from `backend/`: `docker compose -f docker-compose.local.yml up -d`. The addresses in
`.env.example` match them.

At start-up the API contacts MongoDB, Elasticsearch and ServiceNow, and downloads the embedding and reranking models on
first use. Starting took 1.5 to 3 minutes on the test computer.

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
2. `uv sync --locked`. If Windows reports that a path is too long, use a short one: `$env:UV_PROJECT_ENVIRONMENT='D:\gv'`.
3. `uv run uvicorn main:app --reload --port 8000`
4. Open `http://localhost:8000/health/ready`. It shows which services answer. `/health` only shows that the API runs.

With Docker: fill in `.env`, then `docker compose up --build`.

- Compose starts only the API, not the databases. Inside the container, `localhost` is the container itself.
- Compose sends logs to AWS CloudWatch, so it needs AWS credentials. Remove its `logging` section for local use.

## Admin API and web client

From `frontend/`:

1. Copy `server/.env.example` to `server/.env` and fill it in. `JWT_SECRET` must be a random value of at least 32
   characters: the server refuses to start otherwise, and the message shows how to create one. The only database the server needs is MongoDB.
2. `npm run install:server`, then `npm run start:server` (port 3000)
3. First time only, from `server/`: `node scripts/create-first-user.mjs "Company" you@example.com First Last`.
   It creates the tenant, the roles and an admin, and prints the password once.
4. `npm run install:client`, then `npm run start:client:local` (port 4200)

The addresses for other environments are placeholders (`example.com`). Set your own in `client/src/environments/`, and allow
your web address in `backend/main.py` and `server/src/main.ts`.

## Before production

- Add authentication to the AI API, and guards to the Admin API.
- Fix the missing access filters and the sign-on check.
- If the admin API runs behind a proxy or load balancer, set `TRUST_PROXY`. Otherwise all visitors share one login limit.
- Keep secrets in a secrets manager. Allow only the exact frontend addresses in the CORS list in `main.py`.
- Point the monitoring to `/health/ready`.
- Define backups, retention and restore steps for MongoDB, Milvus, Elasticsearch and Neo4j.
