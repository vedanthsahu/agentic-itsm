# Agentic ITSM AI API

FastAPI service that answers questions from documents, ServiceNow, Confluence and CloudWatch, and creates
ServiceNow tickets. Python 3.12.

- Setup: [docs/SETUP.md](../docs/SETUP.md)
- Endpoints, modules and data stores: [docs/engineering/ARCHITECTURE.md](../docs/engineering/ARCHITECTURE.md)
- Tests: [docs/engineering/TESTING.md](../docs/engineering/TESTING.md)
- Search quality evaluation: [evaluation/README.md](evaluation/README.md)

## Run

```bash
uv sync --locked
cp .env.example .env                        # then fill in real values
uv run uvicorn main:app --reload --port 8000
```

Interactive API documentation is at `http://localhost:8000/docs`.

## Ask a question

```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "How do I reset my VPN password?", "user_email": "user@example.com"}'
```

The user must exist in MongoDB `users`, with a tenant and at least one role that has permissions.

## Logs

The API writes to `logs/` and to the console.

## License

Proprietary. Internal use only. © 2025 Agentic ITSM
