# Deploying QueryGuard

Everything here is **verified locally**. The steps below run it on the open internet —
they must be done from your machine / a PaaS, because a live deploy needs outbound
network (unavailable in the build sandbox).

## Run locally (fastest sanity check)

```bash
pip install -r requirements.txt
python data/seed_db.py                 # or: SEED_SCALE=large python data/seed_db.py  (50k orders)
uvicorn app.api.main:app --reload      # open http://localhost:8000
pytest -q                              # 69 passed, 3 skipped (Postgres-only skips when no DB)
python eval/run_eval.py                # eval gate
```

## One command: full stack on real Postgres (native RLS)

```bash
docker compose up          # Postgres (schema + data + native RLS) + app, wired together
# open http://localhost:8000
```
`docker-compose.yml` starts Postgres 16, loads `db/postgres_init.sql`
(schema + synthetic data + **native Row-Level Security**: `analyst_role` sees all rows,
`support_role` cannot see enterprise customers), and starts the app with
`DATABASE_URL` pointing at it. Regenerate the init script anytime with
`python data/gen_postgres_init.py`.

**Verify native RLS yourself** (DB-enforced, independent of the app):
```bash
docker compose exec postgres psql -U postgres -d company \
  -c "SET ROLE support_role; SELECT COUNT(*) FROM customers;"   # -> 132 (enterprise hidden)
docker compose exec postgres psql -U postgres -d company \
  -c "SET ROLE analyst_role; SELECT COUNT(*) FROM customers;"   # -> 200
```

## Deploy on Render (recommended, free)

1. Push this repo to GitHub.
2. Render → **New → Blueprint** → pick the repo. It reads `render.yaml` and builds the `Dockerfile`.
3. It goes live at `https://queryguard.onrender.com` (or your chosen name). `/` is the UI.
4. **CI auto-deploy (optional):** copy the service's *Deploy Hook* URL into the repo secret
   `RENDER_DEPLOY_HOOK`. Now every green build on `main` (tests + eval gate pass) auto-deploys.

## Switch from mock to a REAL model

The LLM is provider-abstracted — no code change, just env vars:

| Var | Example |
|---|---|
| `LLM_PROVIDER` | `openai_compat` |
| `LLM_BASE_URL` | `https://api.groq.com/openai/v1` · or OpenAI · GitHub Models · a Kaggle/vLLM tunnel |
| `LLM_API_KEY`  | your key (Render secret — never in code) |
| `LLM_MODEL`    | `llama-3.3-70b-versatile` |

**Kaggle option:** run any open model with `vllm serve` in a Kaggle notebook, expose it
with a tunnel, and set `LLM_BASE_URL` to that URL. Same `/chat/completions` contract.

## Enable semantic (neural) embeddings

`EMBEDDER=auto` uses neural `bge-small` (fastembed) when the model can download, else the
offline hashing fallback. Add `fastembed` to `requirements.txt` for the neural path at deploy.

## MCP server (composability)

```bash
python -m app.mcp_server         # stdio transport
```
Register in an MCP client (e.g. Claude Desktop config) to expose `ask` / `get_schema`
as tools — the same governance (read-only, PII masking, grounding) applies on every call.

## Login / access control (email + password accounts)
- Every visitor **signs up / signs in** with their own email + password. Passwords are hashed
  (PBKDF2-SHA256, salted, 200k iterations); sessions are signed, expiring tokens. All data
  routes (`/query`, `/audit`, `/eval`, `/schema`) require a valid login.
- The **first account** on a fresh deployment becomes the **admin**. Add more admins with
  `ADMIN_EMAILS=you@company.com,teammate@company.com`.
- Set a strong `AUTH_SECRET` in production: `openssl rand -hex 32`.
- Lock sign-ups with `ALLOW_REGISTRATION=false` once your accounts exist.

### Making accounts persist (important on free hosting)
The user store is engine-agnostic: **SQLite** locally, **Postgres** in production.
- **Locally / by default:** accounts live in `data/auth.db` (git-ignored) — fine for dev.
- **On a free host (Render, etc.):** the local disk is **wiped on every restart/redeploy**, so a
  SQLite file forgets accounts and you'd re-register each time. Fix: point the store at a
  **persistent database** by setting one env var — `AUTH_DATABASE_URL` (any Postgres URL;
  `postgres://…`, `postgresql://…` all accepted). Accounts then survive restarts and redeploys.
- **One-click:** `render.yaml` already provisions a free managed `queryguard-db` Postgres and
  wires `AUTH_DATABASE_URL` to it automatically — deploy the Blueprint and persistence just works.
  (Render's free database is deleted after 30 days; for a forever-free DB, create one at
  Neon.tech and paste its URL into `AUTH_DATABASE_URL` instead.)

## Security notes
- Synthetic data only — no real PII.
- API keys (yours for the console, and any BYO-LLM key) are never persisted server-side.
- In production, derive `role` from the authenticated principal (JWT), not the request body.
