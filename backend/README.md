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

Interactive API documentation is at `http://localhost:8000/docs`, once you are logged in to the web client in the same browser.
"Try it out" only works for reading, because changes are only accepted from the web client's address.

## Ask a question

All endpoints except the health checks need a login from the admin API. With `curl`, log in first:

```bash
curl -c login.txt http://localhost:3000/api/auth/login -H "Origin: http://localhost:4200" \
  -H "Content-Type: application/json" -d '{"loginId": "user@example.com", "password": "..."}'
curl -b login.txt http://localhost:8000/ask -H "Origin: http://localhost:4200" \
  -H "Content-Type: application/json" -d '{"question": "How do I reset my VPN password?"}'
```

`login.txt` now holds the login, so delete it afterwards. The person needs a role with permissions.

## Logs

The API writes to `logs/` and to the console.

## License

See the main [README.md](../README.md#license).
