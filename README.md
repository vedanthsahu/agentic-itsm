# Agentic ITSM: developer notes

Background for people working on [Agentic ITSM](https://github.com/vedanthsahu/agentic-itsm): what it is for, what is done
and what comes next. This branch holds only notes. The code is on
[`main`](https://github.com/vedanthsahu/agentic-itsm/tree/main).

Last updated: 2027-01-02, for `main` at commit `d3b9eb5`.

- **This page:** vision, status, plan and how to start
- **[HOW_IT_WORKS.md](HOW_IT_WORKS.md):** a question from start to finish, and the reasons behind the design

## Vision

When something breaks, support staff search in several places: old tickets, the wiki, uploaded documents and system logs.
Agentic ITSM aims to be one chat in front of all of them. It finds the relevant sources, writes one answer, and can create a
ticket if the problem remains.

## Goal

An open-source assistant that anyone can start with one command, try with sample data, and connect to their own systems.

Version 1.0 is ready when:

1. A new user gets from download to first answer with one command and no paid accounts.
2. People see only what they may see, and tests prove it.
3. One failing service does not stop the rest.
4. Name, logo, colours, data sources and AI model are settings, not code.
5. Every change is tested automatically, and answer quality is measured.

It is not meant to replace a ticket system or to support every tool. ServiceNow and Confluence come first.

## Status

This is a demo, **not ready for production**. Access control is not finished: run it only on your own computer or a private
network, with test data.

### Done and on `main`

| Area | What is there |
|---|---|
| Answers | Separate chats for documents, incidents and graph questions, plus an API that combines four sources |
| Tickets | Creation from chat, and automatically from error logs. A repeated log message creates one ticket within 24 hours |
| Failures | Retries, clear errors when document search is down, and answers from the sources that still work |
| Chat fixes | No crash when the classifier is unsure; ordinary questions are no longer taken for "show more" |
| Voice | The voice page matches the live voice server again |
| Accounts | Stronger password storage, limits on login attempts, and reset codes sent by e-mail |
| Login | Sessions in secure cookies that can be ended from the server. Both APIs and voice need the same login. A password reset ends all sessions. Single sign-on is off until it is rebuilt |
| Admin API | Every route says who may use it. Tenant admins manage only their own tenant, and only super admins can hand out super admin rights. Signing up is off by default |
| Uploads | Files without readable text, such as scans, are refused with a reason. Pages that search cannot read are named. A failed upload leaves nothing behind |
| Settings and input | Settings checks at start-up, stricter input checks, and short error messages with a reference number that leads to the details in the logs |
| Search quality | An offline evaluation tool for search and answers, a made-up demo dataset, and first results on public datasets |
| Setup | A Docker Compose file for local databases, example settings, and a script that creates the first user |
| Tests | Tests for all three parts that need no API keys |

The tests use fake services and do not cover everything; see
[TESTING.md](https://github.com/vedanthsahu/agentic-itsm/blob/main/docs/engineering/TESTING.md). These have **not** been tested
against the real service since the last changes: Milvus, OpenAI, ServiceNow, Confluence, AWS, voice and Graph RAG. The Docker
Compose file for the databases has not been run yet either.

### Planned

| Stage | Result |
|---|---|
| 1. Security (in progress; next: access to each file and chat) | Safe to give to other people |
| 2. Runs anywhere | One command, sample data, a choice of AI model (also open models on your own computer), automatic tests on GitHub |
| Alongside: reading documents | PDFs read page by page, text recognition for scans, and a small model that decides how to read difficult pages |
| 3. Reliable and fast | Caching, rate limits, safe repeats, pagination |
| 4. Visible | Structured logs, traces and measured answer quality |
| 5. Interface | Branding by settings, loading and empty states, pages that fit any screen |
| 6. Release | License, contribution guide, final review |

Details: [ROADMAP.md](https://github.com/vedanthsahu/agentic-itsm/blob/main/docs/ROADMAP.md).

## Start working on it

1. Follow [SETUP.md](https://github.com/vedanthsahu/agentic-itsm/blob/main/docs/SETUP.md).
2. Run the tests before you change anything. They need no services or API keys; the web client tests need Chrome.

   | Part | Folder | Command |
   |---|---|---|
   | AI API | `backend/` | `python -m pytest tests -q` |
   | Admin API | `frontend/server/` | `npm ci`, then `npm test` |
   | Web client | `frontend/client/` | `npm ci`, then `npm test` |

3. Work in small steps: a failing test, the change, all tests, then a push. Update the documentation with the code.

Good to know:

- Open the web client at `http://localhost:4200`, not `127.0.0.1`: both APIs accept changes only from the address in
  `APP_URL`.
- The first admin is created with `npm run create-first-user` on the server; the API has no way to do it.
- After an update, compare your `.env` files with the examples. The admin API needs `LOGIN_PRIVATE_KEY` and the AI API
  `LOGIN_PUBLIC_KEY`; SETUP.md explains how to create them.
- An expected failure (`xfail`) in the backend tests marks a known bug. After fixing it, remove the marker and keep the test.
- Search changes need measurements. Changes proven only on public data stay switched off by default.
- Add new design decisions to the end of
  [ARCHITECTURE_DECISIONS.md](https://github.com/vedanthsahu/agentic-itsm/blob/main/docs/engineering/ARCHITECTURE_DECISIONS.md).
- The repository is public. Never commit keys, real tickets, customer data or internal addresses.
- No license has been chosen yet, so all rights are reserved for now.

The project started from code that a team had already written. The first commit imports it; later commits build on it.
