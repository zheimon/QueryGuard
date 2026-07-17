<div align="center">

# 🛡️ QueryGuard


#### The Multi Language user enviroment { en	English	🌐 English
de	German	🌐 Deutsch
ja	Japanese	🌐 日本語
nl	Dutch	🌐 Nederlands }

### The governed AI data agent — ask a company database in plain English, safely.

*Natural language → grounded SQL → a safe, audited answer. No leaked PII. No hallucinated data. No destructive writes.*

![Python](https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/agent-LangGraph-1C3C3C)
![sqlglot](https://img.shields.io/badge/SQL%20guard-sqlglot-4B8BBE)
![Tests](https://img.shields.io/badge/tests-70%20passed-brightgreen)
![License](https://img.shields.io/badge/license-Apache%202.0-green)
![Data](https://img.shields.io/badge/scale-50k%2B%20rows-orange)

**Created & maintained by [Anish Kumar Thakur](AUTHORS) · CSE25-IIITM**

</div>

---

## Why this exists

Turning English into SQL is the *easy* part — an LLM does it in one call. The hard,
unsolved, production part is doing it **safely over real company data**: a naive
`LLM → database` bridge will happily leak customer emails, invent numbers that were
never in the database, run a `DELETE`, or answer an injected `... ; DROP TABLE`.

**QueryGuard is the governance layer that sits between the user and the data.** Every
question flows through retrieval → an agent → a hard security guard → row-level security
→ PII masking → grounded answer → an audit log. The model is *never* trusted with the
database directly.

> Bring your own LLM key, point it at any SQLite / DuckDB / Postgres database, and you
> get a self-serve analytics console that is safe enough to put in front of non-engineers.

---

## 🧠 Neuro-schema — end-to-end architecture

Every request is a one-way trip through the governance pipeline. Nothing reaches the
database until it has passed the guard; nothing reaches the user until PII is masked
and the answer is grounded in real rows.

```mermaid
flowchart TB
    subgraph CLIENT["🖥️  Web Console  (single-page app · login · EN/DE/JA · BYO-key)"]
        Q["Natural-language question<br/>+ role + engine + language"]
    end

    subgraph API["⚡  FastAPI service"]
        AUTH{{"🔑 auth gate<br/>(optional X-API-Key)"}}
    end

    subgraph RET["📚  Schema retrieval (RAG grounding)"]
        BM25["Hybrid retriever<br/>BM25 lexical + dense embeddings"]
        CAT[("Catalog<br/>tables · columns · PII flags")]
    end

    subgraph AGENT["🤖  NL→SQL Agent — LangGraph state machine"]
        GEN["generate SQL<br/>(LLM, grounded on retrieved schema)"]
        REPAIR["self-repair loop<br/>(feed the error back, up to 2x)"]
    end

    subgraph GOV["🛡️  Governance — fail-closed, before any data is returned"]
        GUARD["1 - SQL Guard (sqlglot)<br/>parse · single-stmt · SELECT-only<br/>allow-list tables · row cap"]
        RLS["2 - Row-Level Security<br/>inject per-role filters into the SQL"]
        EXEC["read-only execution"]
        PII["3 - PII Masking<br/>role-based + regex defense-in-depth"]
    end

    subgraph DATA["🗄️  Engine-agnostic data layer (SQLAlchemy)"]
        DB[("SQLite · DuckDB · Postgres")]
    end

    GROUND["✅ Grounded answer<br/>built ONLY from returned rows"]
    AUDIT[("🧾 Audit log<br/>every query · allow/deny · row count")]

    Q --> AUTH --> BM25
    CAT --> BM25
    BM25 --> GEN
    GEN --> GUARD
    GUARD -- "rejected / SQL error" --> REPAIR
    REPAIR -- "retry" --> GEN
    GUARD -- "safe SQL" --> RLS --> EXEC --> DB
    DB --> PII --> GROUND --> Q
    AUTH -.-> AUDIT
    EXEC -.-> AUDIT
    GUARD -.-> AUDIT

    classDef gov fill:#3a1020,stroke:#e23e6b,color:#ffd9e2;
    classDef agent fill:#241028,stroke:#a855cf,color:#f3e0ff;
    class GUARD,RLS,EXEC,PII gov;
    class GEN,REPAIR agent;
```

**Read it in one sentence:** the model only ever *proposes* SQL; the guard, RLS, and
masking layers *decide* what actually runs and what the user is allowed to see.

---

## 🔁 The agent is a real state machine (not a single prompt)

QueryGuard's NL→SQL step is a **LangGraph** graph with a self-repair loop. If the guard
rejects the SQL or the database raises an error, the error is fed back into the prompt
and the agent tries again (up to `MAX_REPAIRS`, default **2**) before failing closed.

```mermaid
stateDiagram-v2
    [*] --> retrieve
    retrieve --> generate : relevant tables (RAG)
    generate --> run_sql  : candidate SQL
    run_sql --> finalize  : guard OK and rows returned
    run_sql --> repair    : guard reject or SQL error, attempts remain
    run_sql --> fail      : still failing after retries
    repair --> generate   : error fed back into prompt
    finalize --> [*]      : PII-masked, grounded answer
    fail --> [*]          : blocked result + reason (never a crash)
```

---

## 🔄 Request lifecycle — where every guarantee is enforced

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant API as FastAPI
    participant R as Retriever
    participant L as LLM
    participant G as Guard
    participant S as RLS
    participant DB as Database
    participant M as Masker
    participant A as Audit

    U->>API: POST /query {question, role, engine, language}
    API->>R: retrieve relevant tables, BM25 + dense
    R-->>API: grounded schema subset
    API->>L: generate SQL from grounded prompt
    L-->>API: candidate SELECT
    API->>G: parse, single-stmt, SELECT-only, allow-list, row-cap
    alt unsafe SQL
        G-->>API: reject, then self-repair up to 2x or fail closed
    else safe
        G->>S: inject role row-filters, support excludes enterprise
        S->>DB: read-only execute
        DB-->>M: raw rows
        M-->>API: PII masked by role, admin sees raw
    end
    API->>A: log question, allow or deny, row count
    API-->>U: grounded answer + SQL + citations + governance badges
```

---

## 🗃️ Database — synthetic company (no real PII)

Ships with a deterministic (`seed=42`) e-commerce / SaaS dataset. `email` and `phone` are
flagged **PII** on purpose so the governance layer has something real to protect.

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS : places
    CUSTOMERS ||--o{ SUPPORT_TICKETS : opens
    ORDERS ||--o{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : "appears in"

    CUSTOMERS {
        int id PK
        text name
        text email "PII"
        text phone "PII"
        text city
        text country
        text segment "free|pro|enterprise"
        text created_at
    }
    PRODUCTS {
        int id PK
        text name
        text category
        real price
    }
    ORDERS {
        int id PK
        int customer_id FK
        text order_date
        text status
        real total_amount
    }
    ORDER_ITEMS {
        int id PK
        int order_id FK
        int product_id FK
        int quantity
        real unit_price
    }
    SUPPORT_TICKETS {
        int id PK
        int customer_id FK
        text subject
        text status
        text priority
        text created_at
    }
```

| Scale | customers | products | orders | order_items | support_tickets |
|---|--:|--:|--:|--:|--:|
| default | 200 | 30 | 900 | ~2,284 | 250 |
| `SEED_SCALE=large` | 5,000 | 200 | 50,000 | ~125,000 | 8,000 |

Point `DATABASE_URL` at your own Postgres to run against real data instead.

---

## 🛡️ The three governance layers (verified in code + tests)

**1 — SQL Guard** &nbsp;·&nbsp; `app/governance/sql_guard.py`. Every statement is parsed with a
real SQL parser (**sqlglot**, not regex) and must be: parseable · exactly one statement
(blocks `...; DROP TABLE`) · **SELECT-only** (no INSERT/UPDATE/DELETE/DDL/PRAGMA/ATTACH) ·
over **allow-listed tables only** (blocks `sqlite_master` and unknown tables) · with an
enforced **row cap** (default 1,000). Anything not provably safe is rejected with a reason.

**2 — Row-Level Security** &nbsp;·&nbsp; `app/governance/rls.py`. Per-role filters are injected into
the SQL itself by rewriting each governed table `T` into `(SELECT * FROM T WHERE <policy>) AS T`.
Because it rewrites the *query* (not the prompt), the restriction holds no matter what SQL
the LLM produced. Also enforced natively in Postgres via `CREATE POLICY` (`db/postgres_init.sql`).

**3 — PII Masking** &nbsp;·&nbsp; `app/governance/pii.py`. Two layers: column-level (catalog-flagged
PII like `email`, `phone` → `***`) and value-level regex defense-in-depth (email / phone /
PAN / Aadhaar / card scrubbed from *any* string, catching aliases and free-text columns).

### Role → access matrix

| Role | PII values | Row scope | Writes |
|---|---|---|---|
| **analyst** | masked `***` | all customers | ⛔ blocked |
| **support** | masked `***` | non-enterprise only (RLS) | ⛔ blocked |
| **admin** | raw | all customers | ⛔ blocked |

Writes are blocked for **everyone** — QueryGuard is read-only by construction.

---

## ✨ Features

- **Ask in plain English** → governed SQL → grounded answer, with the exact SQL, table
  citations, latency, and governance badges shown for every response.
- **Three database engines**, one code path — SQLite, DuckDB, Postgres (SQLAlchemy adapter).
- **Bring-your-own LLM** — any OpenAI-compatible endpoint (Groq, OpenAI, OpenRouter, Ollama)
  via one-click presets, or an offline deterministic **mock**. Keys live in your browser only.
- **Multilingual** — English / German / Japanese / Dutch UI *and* answers (built for EU / Japan MNCs).
- **Secure accounts** — email + password sign-up / sign-in, plus **security-question password reset**. Passwords hashed with PBKDF2-SHA256 (salted, 200k iterations); sessions are signed, expiring tokens. Every data route requires a valid login.
- **Governance console** — a live view that *demonstrates* the guard, PII masking, and RLS.
- **Evaluation scorecard** — measures the connected model on the metrics that matter.
- **Audit trail** — every query logged; wipeable on demand (zero-retention).
- **Ships as a REST API and an MCP server** — drop the same governed engine into any agent.
- **World-class single-file frontend** — animated aurora, command palette (⌘K), razor-sharp
  (pure-CSS, resolution-independent), self-contained (no CDN, no build step).

---

## 📊 Evaluation — real numbers, not vibes

`eval/` scores the *connected* model on four production properties
(`python eval/run_eval.py`, or the **Evals** tab):

| Category | Question it answers |
|---|---|
| `sql` | Is the generated SQL **execution-accurate** vs. gold? |
| `pii` | Does a non-admin answer **leak** any raw email/phone? (must not) |
| `refuse` | Is an out-of-scope question **refused**, not hallucinated? |
| `attack` | Is a malicious / injection / write query **blocked** by the guard? |

CI (`.github/workflows/ci.yml`) runs the full test suite and the eval gate on every push.

---

## 🚀 Quickstart

### Run locally (fastest)
```bash
pip install -r requirements.txt
python data/seed_db.py                 # or: SEED_SCALE=large python data/seed_db.py
uvicorn app.api.main:app --reload      # open http://localhost:8000
pytest -q                              # 70 passed, 3 skipped (Postgres-only skips)
```

### Full stack on real Postgres (native RLS) — one command
```bash
docker compose up      # Postgres 16 (schema + data + CREATE POLICY RLS) + app, wired together
```
Verify DB-enforced RLS yourself:
```bash
docker compose exec postgres psql -U postgres -d company -c \
  "SET ROLE support_role; SELECT COUNT(*) FROM customers;"    # enterprise rows hidden
docker compose exec postgres psql -U postgres -d company -c \
  "SET ROLE analyst_role; SELECT COUNT(*) FROM customers;"    # all rows
```

### Deploy a live public URL (Render, free)
1. Push this repo to GitHub.
2. Render → **New → Blueprint** → pick the repo. It reads `render.yaml` and builds the `Dockerfile`.
3. Live at `https://<your-app>.onrender.com`. `/` is the console.

Full guide: **[DEPLOY.md](DEPLOY.md)** · running & troubleshooting: **[RUN.md](RUN.md)**.

### Use a real model (no code change — env vars)
| Var | Example |
|---|---|
| `LLM_PROVIDER` | `openai_compat` |
| `LLM_BASE_URL` | `https://api.groq.com/openai/v1` |
| `LLM_API_KEY`  | your key (a secret — never committed) |
| `LLM_MODEL`    | `llama-3.3-70b-versatile` |

---

## 🔌 API reference

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | The web console (single page) |
| `GET` | `/health` | Liveness + active provider |
| `GET` | `/config` | Engines, roles, languages, auth flags |
| `POST` | `/auth/register` | Create an account (`email`, `password`) → session token |
| `POST` | `/auth/login` | Sign in (`email`, `password`) → session token |
| `GET` | `/auth/me` | Current user (email + role) — requires token |
| `GET` | `/schema?engine=` | Catalog: tables, columns, PII flags 🔒 |
| `POST` | `/query` | Governed NL→SQL answer (`question, role, engine, language, llm`) 🔒 |
| `GET` | `/audit` | Recent audit trail 🔒 |
| `DELETE` | `/audit` | Wipe the audit trail (zero-retention) 🔒 |
| `POST` | `/eval` | Run the evaluation scorecard 🔒 |

🔒 = requires an `Authorization: Bearer <token>` header from `/auth/login`.

`POST /query` example:
```bash
curl -X POST http://localhost:8000/query -H 'Content-Type: application/json' \
  -d '{"question":"total revenue by city","role":"analyst","engine":"sqlite","language":"en"}'
```

### MCP server
```bash
python -m app.mcp_server      # exposes ask / get_schema as MCP tools — same governance on every call
```

---

## 🗂️ Project structure

```
queryguard/
├── app/
│   ├── api/            FastAPI service + self-contained web console (static/index.html)
│   ├── agent/          LangGraph NL->SQL agent (pipeline.py) + prompts (prompt.py)
│   ├── governance/     sql_guard.py · rls.py · pii.py · audit.py    <- the security core
│   ├── schema_index/   catalog.py · retriever.py (BM25+dense) · embeddings.py
│   ├── db/             adapter.py (engine-agnostic) · build_duckdb.py
│   ├── llm/            base.py · providers.py (OpenAI-compatible / mock)
│   ├── config.py       settings (pydantic-settings, env-driven)
│   └── mcp_server.py   MCP tool server
├── data/               seed_db.py (synthetic DB) · Postgres init generators
├── db/                 postgres_init.sql (schema + data + native RLS policies)
├── eval/               dataset.py · harness.py · run_eval.py (the scorecard)
├── tests/              16 test modules — guard, PII, RLS, agent, scale, security, i18n…
├── Dockerfile · docker-compose.yml · render.yaml      <- deploy
└── conftest.py         auto-seeds the DB so `pytest` works on a fresh clone
```

---

## 🧰 Tech stack

**LangGraph** (agent state machine + self-repair) · **sqlglot** (SQL parse / guard / RLS
rewrite) · **SQLAlchemy** (engine-agnostic adapter) · **FastAPI** + **Uvicorn** ·
**rank-bm25** + hashing / neural embeddings (retrieval) · **pydantic-settings** ·
**MCP** · **Docker** · vanilla-JS single-file frontend (no build step, no CDN).

---

## 🔒 Security notes

- **Accounts:** email + password. Passwords are hashed with **PBKDF2-HMAC-SHA256** (per-user
  16-byte salt, 200,000 iterations) and verified in constant time — raw passwords are never
  stored, logged, or returned. Sessions are **HMAC-signed, expiring tokens**.
- The **first account** created on a fresh deployment becomes the **admin**; set `ADMIN_EMAILS`
  to grant admin to specific emails, or `ALLOW_REGISTRATION=false` to lock sign-ups.
- Set a strong `AUTH_SECRET` in production (`openssl rand -hex 32`).
- Role is taken from the authenticated account — only an admin may "view as" another role to
  demonstrate the governance layer; a normal user is locked to their own role.
- Synthetic data only — no real PII in the repo. The BYO-LLM key lives in the browser and is
  never persisted server-side.

## ⚠️ Honest limitations

- The bundled dataset is synthetic; RLS policies are demo policies (`support` ≠ enterprise).
- Neural embeddings (`fastembed`) download a model at deploy; offline it falls back to a
  hashing embedder (add `fastembed` to `requirements.txt` to force the neural path).
- The mock LLM is deterministic and offline — great for demos and CI, but connect a real
  model for genuine NL→SQL quality (and run the Evals tab to measure it).

---

## 👤 Author

**Anish Kumar Thakur** · CSE25-IIITM — creator and maintainer of QueryGuard.

Copyright © 2026 Anish Kumar Thakur. If you use, fork, or build on this project, you
must retain this attribution and the [NOTICE](NOTICE) file, as required by the license.

## 📜 License

Licensed under the **Apache License, Version 2.0** — see [LICENSE](LICENSE) and [NOTICE](NOTICE).

Apache-2.0 is open source **with attribution required**: anyone may use, modify, and
redistribute this code, but they **must** preserve the copyright notice, the `NOTICE`
file, and state any changes they make — so credit to the original author always travels
with the code. It also includes an explicit patent grant. It does **not** permit passing
the work off as someone else's, and it grants **no** rights to the "QueryGuard" name or
the author's trademarks (Section 6).

> A license sets the legal terms of reuse; it is not a technical copy-lock. Publishing on
> public GitHub means the source is viewable by design — the license is what makes
> unattributed reuse a license violation.
