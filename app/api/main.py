# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
FastAPI service for QueryGuard — full backend behind one UI.

  GET  /                 — the web console (single page, all features)
  GET  /health           — liveness + default provider
  GET  /config           — engines available, whether a server key is set, roles
  GET  /schema           — catalog (tables, columns, PII flags) for an engine
  POST /query            — governed NL->SQL answer (role + engine + bring-your-own LLM key)
  GET  /audit            — recent audit trail (shared across requests)
  POST /eval             — run the eval scorecard with the chosen LLM

Bring-your-own-key: the LLM config can be sent per request (provider/base_url/api_key/model).
Keys are used only for that request — never persisted, never logged.
"""

from __future__ import annotations

import os
from dataclasses import asdict

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.agent.pipeline import NL2SQLAgent
from app.auth import tokens
from app.auth.store import UserStore
from app.config import settings
from app.db.build_duckdb import sqlite_to_duckdb
from app.governance.audit import AuditLog
from app.llm.providers import MockLLM, OpenAICompatLLM, get_llm

app = FastAPI(title="QueryGuard", version="1.0.0",
              description="Governed AI data agent — every feature, one UI, secure per-user accounts.")

_STATIC = os.path.join(os.path.dirname(__file__), "static")
_AUDIT = AuditLog()                 # shared so /audit shows history across requests
_catalog_cache: dict[str, object] = {}
_USERS = UserStore(settings.auth_database_url or settings.auth_db_path)
_ADMIN_EMAILS = {e.strip().lower() for e in settings.admin_emails.split(",") if e.strip()}


def _secret() -> str:
    return _USERS.signing_secret(settings.auth_secret)


# ---------- request models ----------
class LLMOverride(BaseModel):
    provider: str | None = None     # "openai_compat" | "mock"
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None


class Credentials(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=1, max_length=200)


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=1, max_length=200)
    security_question: str = Field(..., min_length=1, max_length=200)
    security_answer: str = Field(..., min_length=1, max_length=200)


class ForgotRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)


class ResetRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    answer: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(..., min_length=1, max_length=200)


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    role: str = Field("analyst", pattern="^(analyst|support|admin)$")
    engine: str = Field("sqlite", pattern="^(sqlite|duckdb|postgres)$")
    language: str = Field("en", pattern="^(en|de|ja|nl)$")
    llm: LLMOverride | None = None


class EvalRequest(BaseModel):
    llm: LLMOverride | None = None


# ---------- helpers ----------
def _resolve_db_url(engine: str) -> str:
    if engine == "sqlite":
        return f"sqlite:///{os.path.abspath(settings.db_path)}"
    if engine == "duckdb":
        p = os.path.abspath(os.path.join(os.path.dirname(settings.db_path), "company.duckdb"))
        sqlite_to_duckdb(os.path.abspath(settings.db_path), p)
        return f"duckdb:///{p}"
    if engine == "postgres":
        if not settings.database_url or "postgres" not in settings.database_url:
            raise HTTPException(400, "Postgres not configured — set DATABASE_URL and reload.")
        return settings.database_url
    raise HTTPException(400, f"unknown engine: {engine}")


def _build_llm(ov: LLMOverride | None):
    if ov and ov.provider == "mock":
        return MockLLM()
    if ov and ov.api_key and ov.base_url:
        return OpenAICompatLLM(ov.base_url, ov.api_key, ov.model or settings.llm_model)
    return get_llm()                # falls back to server .env (or mock)


def _agent(engine: str, ov: LLMOverride | None) -> NL2SQLAgent:
    db_url = _resolve_db_url(engine)
    agent = NL2SQLAgent(db_url, llm=_build_llm(ov), max_rows=settings.max_rows,
                        catalog=_catalog_cache.get(db_url),
                        audit=(_AUDIT if settings.audit_enabled else None))
    _catalog_cache[db_url] = agent.catalog     # cache introspection, not the key
    return agent


def require_user(authorization: str | None = Header(default=None),
                 x_auth_token: str | None = Header(default=None)) -> dict:
    """Authenticate the request from a Bearer session token. Returns the user claims."""
    token = ""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    elif x_auth_token:
        token = x_auth_token.strip()
    claims = tokens.verify(_secret(), token) if token else None
    if not claims:
        raise HTTPException(status_code=401, detail="not signed in — please log in")
    return claims


# ---------- routes ----------
@app.get("/")
def index():
    return FileResponse(os.path.join(_STATIC, "index.html"))


@app.get("/health")
def health():
    return {"status": "ok", "provider": settings.llm_provider}


@app.get("/config")
def config():
    return {
        "engines": ["sqlite", "duckdb"] + (["postgres"] if settings.database_url else []),
        "postgres_configured": bool(settings.database_url),
        "server_key_set": settings.llm_provider == "openai_compat" and bool(settings.llm_api_key),
        "auth_required": True,                       # user accounts always gate the app
        "allow_registration": settings.allow_registration,
        "default_provider": settings.llm_provider,
        "default_model": settings.llm_model,
        "roles": ["analyst", "support", "admin"],
        "languages": ["en", "de", "ja", "nl"],
    }


# ---------- auth routes ----------
@app.post("/auth/register")
def register(req: RegisterRequest):
    if not settings.allow_registration:
        raise HTTPException(status_code=403, detail="registration is disabled on this deployment")
    # first account created on a fresh deployment is the owner/admin; configured
    # ADMIN_EMAILS are also admins; everyone else is an analyst.
    is_admin = req.email.strip().lower() in _ADMIN_EMAILS or _USERS.count() == 0
    role = "admin" if is_admin else "analyst"
    try:
        user = _USERS.create(req.email, req.password, role=role,
                             security_question=req.security_question,
                             security_answer=req.security_answer)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    token = tokens.issue(_secret(), user.email, user.role, settings.token_ttl_hours * 3600)
    return {"token": token, "email": user.email, "role": user.role}


@app.post("/auth/login")
def login(cred: Credentials):
    user = _USERS.authenticate(cred.email, cred.password)
    if not user:
        raise HTTPException(status_code=401, detail="incorrect email or password")
    token = tokens.issue(_secret(), user.email, user.role, settings.token_ttl_hours * 3600)
    return {"token": token, "email": user.email, "role": user.role}


@app.post("/auth/forgot")
def forgot(req: ForgotRequest):
    """Return the account's security question so the user can prove identity to reset."""
    q = _USERS.security_question(req.email)
    if not q:
        raise HTTPException(status_code=404, detail="no account found with that email")
    return {"email": req.email.strip().lower(), "security_question": q}


@app.post("/auth/reset")
def reset(req: ResetRequest):
    """Reset the password after verifying the security answer."""
    try:
        ok = _USERS.reset_password(req.email, req.answer, req.new_password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not ok:
        raise HTTPException(status_code=401, detail="that answer is incorrect")
    return {"reset": True}


@app.get("/auth/me")
def me(user: dict = Depends(require_user)):
    return {"email": user["sub"], "role": user["role"]}


@app.get("/schema", dependencies=[Depends(require_user)])
def schema(engine: str = "sqlite"):
    cat = _agent(engine, None).catalog
    return {"engine": engine, "tables": [
        {"name": t.name, "columns": t.column_names(), "pii": t.pii_columns()}
        for t in cat.tables
    ]}


@app.post("/query")
def query(req: QueryRequest, user: dict = Depends(require_user)):
    # role is the authenticated account's role; only an admin may 'view as' another
    # role (to demonstrate the governance layer) — everyone else is locked to their own.
    effective_role = req.role if user.get("role") == "admin" else user.get("role", "analyst")
    r = _agent(req.engine, req.llm).answer(req.question, role=effective_role, language=req.language)
    out = asdict(r)
    out["engine"] = req.engine
    return out


@app.get("/audit", dependencies=[Depends(require_user)])
def audit(limit: int = 25):
    return {"entries": _AUDIT.entries[-limit:][::-1], "enabled": settings.audit_enabled}


@app.delete("/audit", dependencies=[Depends(require_user)])
def clear_audit():
    _AUDIT.entries.clear()          # wipe the in-memory trail on demand
    return {"cleared": True}


@app.post("/eval", dependencies=[Depends(require_user)])
def run_eval(req: EvalRequest):
    from eval.harness import run
    agent = _agent("sqlite", req.llm)                 # gold comparison is on the sqlite dataset
    report = run(agent, os.path.abspath(settings.db_path))
    return report
