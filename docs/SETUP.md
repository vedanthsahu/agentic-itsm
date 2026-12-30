# Setup

Last updated: 2026-12-29.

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

1. Copy `.env.example` to `.env` and fill it in. Git ignores `.env`. The API does not start without `LOGIN_PUBLIC_KEY`: set up the
   [admin API](#admin-api-and-web-client) first, then run `npm run --silent public-key` in `frontend/server/` to print it.
2. `uv sync --locked`. If Windows reports that a path is too long, use a short one: `$env:UV_PROJECT_ENVIRONMENT='D:\gv'`.
3. `uv run uvicorn main:app --reload --port 8000`
4. Open `http://localhost:8000/health/ready`. It shows which services answer. `/health` only shows that the API runs.

With Docker: fill in `.env`, then `docker compose up --build`.

- Compose starts only the API, not the databases. Inside the container, `localhost` is the container itself.
- Compose sends logs to AWS CloudWatch, so it needs AWS credentials. Remove its `logging` section for local use.

## Admin API and web client

From `frontend/`:

1. `npm run install:server`
2. Copy `server/.env.example` to `server/.env` and fill it in. `npm run --silent create-secrets`, run from `server/`, prints
   `JWT_SECRET` and `LOGIN_PRIVATE_KEY`. The server refuses to start without them. The only database it needs is MongoDB.
3. First time only, from `server/`: `npm run build`, then
   `npm run --silent create-first-user -- "Company" you@example.com First Last`.
   It creates the tenant, the roles and an admin in the database from `.env`, and prints the password once.
4. `npm run start:server` (port 3000)
5. `npm run install:client`, then `npm run start:client:local`. Open `http://localhost:4200`, not `127.0.0.1`: logins only work from
   the address in `APP_URL`.

**Everyone who already has a `backend/.env`** must add `LOGIN_PUBLIC_KEY`. If logs are turned into tickets, also add `LOG_INGEST_KEY`
and let the log forwarder send it as `Authorization: Bearer <key>`. `CORS_ORIGINS` is no longer used.

**Everyone who already has a `server/.env`** must add `LOGIN_PRIVATE_KEY` and log in once more. `EXPIRES_IN`, `SSO_SERVER_URL` and
`SSO_REDIRECT_URL` are no longer used. Single sign-on is switched off until it is rebuilt with OpenID Connect.

**Creating accounts:** admins do this under "Users". New people set their password with "Forgot password", which needs the
e-mail settings. To let people create their own account, set `ALLOW_SIGN_UP=true`. It is off by default.

### On a server

- The web client and both APIs must share one address. Let a reverse proxy send `/api` to the admin API, `/ai` to the AI API and
  everything else to the web client. It must remove `/ai` from the path but keep `/api`, and pass on WebSocket connections for
  voice. `client/proxy.conf.json` does this during development.
- Set `APP_URL` to that address in both `.env` files. It must use `https`.
- After replacing `LOGIN_PRIVATE_KEY`, update `LOGIN_PUBLIC_KEY` too.
- Set `TRUST_PROXY` to the number of proxies. Otherwise all visitors share one login limit.

## Before production

- Wait for stage 1 of the [roadmap](ROADMAP.md): access control is not finished.
- Follow "On a server" above.
- Keep secrets in a secrets manager.
- Point the monitoring to `/health/ready`.
- Define backups, retention and restore steps for MongoDB, Milvus, Elasticsearch and Neo4j.
