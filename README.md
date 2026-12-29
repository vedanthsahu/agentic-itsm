# Agentic ITSM

Agentic ITSM answers support questions from company documents, ServiceNow incidents, Confluence pages and
CloudWatch logs. It can also create ServiceNow tickets, and has a voice interface.

## Structure

| Folder | Contents |
|---|---|
| [backend/](backend/) | AI API: Python 3.12, FastAPI, LangGraph |
| [frontend/client/](frontend/client/) | Web client: Angular 18 |
| [frontend/server/](frontend/server/) | Admin API: NestJS. Login, users, tenants and roles |
| [docs/](docs/) | Setup, architecture, decisions and search quality |
| [experiments/](experiments/) | Old prototypes; not part of the product |

## Start here

- **Where it is going:** [docs/ROADMAP.md](docs/ROADMAP.md)
- **Run it:** [docs/SETUP.md](docs/SETUP.md)
- **How it works:** [docs/engineering/ARCHITECTURE.md](docs/engineering/ARCHITECTURE.md)
- **How good the search is:** [docs/engineering/RETRIEVAL_EVALUATION.md](docs/engineering/RETRIEVAL_EVALUATION.md)

## Status

This is a demo under active development, **not ready for production**. Access control is not finished, so run it only
on your own computer or a private network, and only with test data.

Automated tests cover the main paths with fake services. These parts have not been tested against the real service since
the last changes: Milvus document search, OpenAI answers, ServiceNow, Confluence, AWS, voice and Graph RAG.

Planned next: roles and access to each file and chat, then caching and rate limits, monitoring, and a configurable
brand and interface.

## Test

```bash
cd backend
python -m pytest tests -q    # needs no services or API keys
```

## Origin

This project started from code that a team had already written. The first commit imports it; later commits build on it.

## License

No license has been chosen yet, so all rights are reserved for now.
