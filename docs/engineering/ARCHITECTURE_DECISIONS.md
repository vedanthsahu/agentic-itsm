# Architecture decisions

Append new decisions at the end. Do not rewrite old ones; mark them "Superseded by AD-n" instead.

## Decisions found in the existing code

The reasons for these were not recorded anywhere. Where a reason is given, it is an inference.

| Decision | Evidence | Likely reason |
|---|---|---|
| Milvus replaced FAISS | `milvus_service.py` docstring | Scalability (stated in the docstring) |
| Separate retrieval per source: Elasticsearch for incidents, Milvus for files | `rag_snow_service_live.py`, `rag_service.py` | Unknown |
| Cross-encoder for reranking, LLM for filtering incidents | `reranker_service.py`, `llm_filter_incidents` | Unknown |
| One multi-agent graph over ServiceNow, Confluence, documents and logs | `orchestration_service.py` | Unknown |
| Conversation state in hidden HTML comments | `STATE_START` in `rag_snow_service_live.py` | Survives stateless calls (stated in a code comment) |

## AD-1: Evaluation is a separate offline package (2026-12-24, accepted)

`evaluation/` reuses the production embedding model, reranker and query shape, but the API never imports it.
Experiments therefore cannot change production behaviour, and new configurations are JSON, not code.
The cost is that a few query definitions exist twice. The `prod_es` adapter exists to check that they match.

## AD-2: Relevance labels must name who verified them (2026-12-24, accepted)

The loader rejects any query without `verified_by`. This prevents generated or guessed labels from
being reported as measurements. Until Agentic ITSM labels exist, only public human-judged benchmarks are used.

## AD-3: The evaluator bypasses `rerank_documents` (2026-12-24, accepted)

`rerank_documents` hides failures by returning the original order. That is reasonable in production, but an
evaluation would silently score "no reranking" as "reranking". The evaluator calls the same model directly.

## AD-4: Known bugs are recorded as strict expected failures (2026-12-24, accepted)

Bugs whose fix changes production behaviour get a test marked `xfail(strict=True)`. The suite stays green,
the bug stays reproducible, and fixing it forces the marker to be removed.

## AD-5: Documentation lives at the repository root (2026-12-24, accepted)

It covers both the backend and the frontend, so `docs/` sits above them.

## AD-8: Search improvements ship switched off (2026-12-24, accepted)

A ranking change proven only on public data goes behind a setting whose default keeps the current behaviour.
`ES_EXACT_MATCH_BOOST` is the first case. The owner turns it on after a check on Agentic ITSM data.

## AD-9: Outages are reported, not hidden (2026-12-25, accepted)

When document search is down, the API answers with HTTP 503 instead of "nothing found". A failed Milvus connection is not
tried again for 10 seconds, so that requests do not queue up. `/query` continues with the sources that work.

## AD-10: Repeated log messages are claimed in MongoDB (2026-12-25, accepted)

Before creating a ticket, the API stores a fingerprint of the message, without times and IDs, in `incident_log_claims`.
A second message with the same fingerprint within 24 hours is skipped. If ticket creation fails, the claim is released.

## AD-11: Passwords, login limits and reset codes (2026-12-26, accepted)

- **Passwords** are stored with Argon2id (19 MiB, 2 passes, 1 thread). Older bcrypt hashes still work and are replaced at the
  next login. New passwords need 12 characters and must not be common ones. There are no rules about symbols.
- **Limits:** 5 failed logins per account and 50 per address, then a wait of up to 15 minutes. Requests for reset codes have the
  same limits. The counters are in MongoDB, so the limits hold across several servers without Redis.
- **Cost of the limits:** somebody can lock another person's login for 15 minutes by guessing. A password reset lifts it.
- **Reset codes** have 8 digits, work once, for 10 minutes and 5 tries, and are stored as a keyed hash.
- **Answers** to a failed login or a forgotten password do not show whether the account exists.

## AD-12: Sessions and login cookies (2026-12-28, accepted)

- **Two tokens:** one proves the login for 15 minutes; the other renews it. A session ends after 7 days at most.
- **Renewal tokens work once.** If an old one appears again, it was copied, so the session ends. For 10 seconds an old token is still
  tolerated, because two browser tabs can renew at the same moment.
- **Signature:** ES256, so that another service can check a login with the public key without being able to create one.
- **Cookies:** scripts cannot read them (`HttpOnly`). Browser storage holds nothing about the login. On `https` they are also `Secure` and
  use the `__Host-` prefix.
- **One address:** the web client reaches the admin API at `/api` through a proxy. Changes are only accepted from `APP_URL`.
- **Checked at every request:** the session, the person and the roles are read from MongoDB. Logging out, disabling a person or changing
  a role works at once. The cost is three small queries per request.
- **A password reset ends all sessions.** Each session remembers a number stored with the user, and the reset raises that number in the
  same write as the new password. No session can survive because a second write failed.
- **Single sign-on is off** until it is rebuilt with OpenID Connect.

## AD-13: The AI API uses the same login (2026-12-29, accepted)

- **It can check logins, not create them.** The admin API signs them; the AI API only has the public key.
- **Closed unless listed:** one guard stands in front of all endpoints, the voice server and the API documentation. Only the health
  checks are public. A test asks every route of the real API, so a new endpoint cannot be left open by mistake.
- **The person comes from the login.** Requests no longer contain an e-mail address or tenant for this.
- **Same rules as the admin API (AD-12):** the session and the person are read from MongoDB at every request, and changes must come
  from `APP_URL`. The cost is two small queries per request.
- **Voice:** a call uses the same cookie. The login is checked again every 10 seconds, so a call ends soon after it.
- **Log forwarders have no login.** They send a key, `LOG_INGEST_KEY`, which only opens the two endpoints that turn logs into tickets.
  Without a key in the settings, these endpoints accept nothing.

## AD-14: Access to the admin API (2026-12-30, accepted)

- **Closed unless opened:** every route says who may use it: everyone, people who are logged in, tenant admins or super admins. A
  route that says nothing answers nobody. A test compares all routes with a written list.
- **Permissions decide, not role names.** `tenant_admin` and `super_admin` are permissions that a role can contain, because every
  tenant names its own roles. A super admin may do everything a tenant admin may, in all tenants.
- **The tenant comes from the login.** For everybody except super admins, other tenants answer "not found". Super admins choose a
  tenant with `?tenant_id=`. Roles and permissions are always looked up together with their tenant, because names repeat.
- **No way up:** only a super admin can put `super_admin` into a role, give such a role to a person, or change a person or role that
  has it. People only get roles that exist in their tenant.
- **Own profile:** people change their own name at `/auth/profile`, which accepts nothing else.
- **Signing up is off** unless `ALLOW_SIGN_UP=true`. Tenant names are only shown to visitors when it is on.
- **The first admin** is created by a script that writes to the database directly. The API has no open door for it.
