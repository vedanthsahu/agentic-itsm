# Roadmap

## Goal

An open-source ITSM assistant that anyone can start with one command, try with sample data, and then connect to their own
systems. It should be safe by default, easy to rebrand, and honest about what works.

**Version 1.0 is ready when:**

1. A new user gets from download to first answer with one command and no paid accounts.
2. People see only what they may see, and tests prove it.
3. One failing service does not stop the rest.
4. Name, logo, colours, data sources and AI model are settings, not code.
5. Every change is tested automatically, and answer quality is measured.

**Not a goal:** replacing a ticket system, or supporting every tool. ServiceNow and Confluence come first, with a clear way to
add others.

## Stages

| Stage | Result | Includes |
|---|---|---|
| 1. Security | Safe to give to other people | Login, roles, access per file and chat, two-admin rule, Argon2id, audit log, secret checks |
| 2. Runs anywhere | One command and a working demo | Docker Compose, demo mode with sample incidents and documents, choice of AI model, automatic tests on GitHub |
| 3. Reliable and fast | Handles repeated requests, load and failures | Redis cache, rate limits, idempotency, transactions, locks and timeouts, pagination, fewer database round trips |
| 4. Visible | Problems and answer quality can be seen | Structured logs, OpenTelemetry, Phoenix for AI traces, answer evaluation |
| 5. Interface | Pleasant on any screen | Branding by settings, loading skeletons, empty states, responsive pages, smooth page changes without layout shifts, search debounce, lazy loading, WebP |
| 6. Release | Version 1.0 | License, contribution guide, security policy, screenshots, final review |

Stage 1 comes first because later work, such as caching, is only safe once the app knows who is asking.

## Decisions

- **Keep Angular, NestJS and FastAPI.** Rewriting would cost a lot and add nothing for users.
- **Redis is optional.** Without it, the app still works on one server. Login and permissions never depend on the cache alone.
- **Cached answers are never shared between people with different access.**
- **Every write that matters is safe to repeat:** creating a ticket or uploading a file twice by accident has one effect.
- **Users see short messages; details go to the logs.** Logs never contain passwords, tokens or full documents.
- **Monitoring uses open standards** and is off unless set up.
- **The interface reacts at once only where that is harmless,** such as feedback. Tickets and permissions show the real result.
- **Search changes need measurements.** See [RETRIEVAL_EVALUATION.md](engineering/RETRIEVAL_EVALUATION.md).

## How changes are made

Small steps: a failing test, the change, all tests, then a push. Documentation changes together with the code.
