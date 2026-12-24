# Agentic ITSM

Agentic ITSM answers support questions from company documents, ServiceNow incidents, Confluence pages and
CloudWatch logs. It can also create ServiceNow tickets, and has a voice interface.

## Structure

| Folder | Contents |
|---|---|
| [backend/](backend/) | AI API: Python 3.12, FastAPI, LangGraph |
| [frontend/client/](frontend/client/) | Web client: Angular 18 |
| [frontend/server/](frontend/server/) | Admin API: NestJS. Login, users, tenants and roles |
| [docs/](docs/) | Setup, architecture, decisions, known issues and current state |
| [experiments/](experiments/) | Old prototypes; not part of the product |

## Start here

- **Run it:** [docs/SETUP.md](docs/SETUP.md)
- **How it works:** [docs/engineering/ARCHITECTURE.md](docs/engineering/ARCHITECTURE.md)
- **How good the search is:** [docs/engineering/RETRIEVAL_EVALUATION.md](docs/engineering/RETRIEVAL_EVALUATION.md)

Do not expose the APIs to untrusted networks. Access control is not finished yet.

## Test

```bash
cd backend
python -m pytest tests -q    # needs no services or API keys
```
