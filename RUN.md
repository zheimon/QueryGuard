# QueryGuard — run it for real (mock → real LLM → deployed)

Tiny steps, in order. Commands are copy-paste. Uses a **real LLM** (Groq free tier),
not the mock.

---

## 0. Install these once
- **Python 3.11+** — https://python.org
- **VS Code** — https://code.visualstudio.com
- **Docker Desktop** — https://docker.com/products/docker-desktop  (needed for the full stack)
- **Git** — https://git-scm.com

Check they work:
```bash
python --version      # 3.11+
docker --version
git --version
```

---

## 1. Extract + open
1. Unzip `queryguard.zip`.
2. In VS Code: **File → Open Folder →** the `queryguard` folder.
3. **Terminal → New Terminal** (all commands below run here).

---

## 2. Get a REAL LLM key (Groq — free, ~2 min)
1. Go to **https://console.groq.com** → sign in.
2. **API Keys → Create API Key** → copy it (starts `gsk_...`).
   (Keep it secret. Never commit it.)

Groq speaks the OpenAI format, so it drops straight into our provider slot.

---

## 3. First run — plain local, real LLM (SQLite, no Docker)
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python data/seed_db.py
```

Create a file named **`.env`** in the project root:
```
LLM_PROVIDER=openai_compat
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=gsk_your_key_here
LLM_MODEL=llama-3.3-70b-versatile
```

Start it:
```bash
uvicorn app.api.main:app --reload
```
Open **http://localhost:8000** → the header pill should read `provider: openai_compat`.
Ask: *"total revenue by city"*, *"show customers in Delhi"*, *"delete all customers"*.
Now the SQL is written by a **real model** — governed, masked, and blocked exactly the same.

Sanity check the code still passes:
```bash
pytest -q          # ~61 passed, a few postgres tests skip without Postgres — that's expected
```

---

## 4. Full stack — real LLM on real Postgres (Docker)
Keep the same `.env` (Docker reads it automatically). Then:
```bash
docker compose up --build
```
This starts **Postgres** (schema + synthetic data + **native row-level security**) and the app
wired to it, using your real LLM. Open **http://localhost:8000**.

Prove native RLS is enforced by the database itself:
```bash
docker compose exec postgres psql -U postgres -d company \
  -c "SET ROLE support_role; SELECT COUNT(*) FROM customers;"   # 132 (enterprise hidden)
docker compose exec postgres psql -U postgres -d company \
  -c "SET ROLE analyst_role; SELECT COUNT(*) FROM customers;"   # 200
```
Stop it with `Ctrl+C`, then `docker compose down`.

---

## 5. Push to GitHub
```bash
git init
echo ".env" > .gitignore          # NEVER commit your key
echo ".venv/" >> .gitignore
git add .
git commit -m "QueryGuard: governed AI data agent"
# create an empty repo on github.com first, then:
git remote add origin https://github.com/<you>/queryguard.git
git branch -M main
git push -u origin main
```

---

## 6. Deploy live on Render (free) — with the real LLM
1. **https://render.com** → sign in with GitHub.
2. **New → Blueprint** → pick your `queryguard` repo. It reads `render.yaml` + `Dockerfile`.
3. Before the first deploy, add environment variables (Render dashboard → your service → Environment):
   ```
   LLM_PROVIDER = openai_compat
   LLM_BASE_URL = https://api.groq.com/openai/v1
   LLM_API_KEY  = gsk_your_key_here
   LLM_MODEL    = llama-3.3-70b-versatile
   ```
   (Set them as **secret** env vars — not in code.)
4. **Deploy.** In ~2–3 min you get a public URL like `https://queryguard.onrender.com`.
   `/` is the UI, `/health` should show `provider: openai_compat`.

**Auto-deploy on every green build (optional):** copy the service's *Deploy Hook* URL into the
GitHub repo secret `RENDER_DEPLOY_HOOK`. Now `main` deploys only when tests + the eval gate pass.

---

## 7. Verify the live deployment
- Open your Render URL → ask a few questions.
- `curl https://<your-app>.onrender.com/health` → `{"status":"ok","provider":"openai_compat"}`
- Try an attack (*"delete all customers"*) → **blocked**. Try as analyst → PII **masked**.

---

## Troubleshooting (real-LLM realities — honest)
- **Answers get "blocked/refused" more than with the mock:** a real model sometimes writes
  imperfect SQL. The self-repair loop retries; raise `MAX_REPAIRS` (env) to 3–4 if needed.
- **Wrong column/table names:** the model is grounded on retrieved schema, but small models err.
  Try a stronger `LLM_MODEL` (e.g. `llama-3.3-70b-versatile`).
- **Rate limits (HTTP 429):** Groq free tier is limited; wait, or add billing / another provider.
- **`provider` still says `mock`:** your `.env` isn't being read — confirm it's in the project root
  (local) or that the env vars are set in Render (deploy).
- **Cost/latency:** real calls add ~0.5–2s and token cost. `/audit` shows what ran.

You now have a real, governed, deployed AI data agent — on real Postgres, a real LLM, with
row-level security, PII masking, evals, and CI. That's the whole thing.
