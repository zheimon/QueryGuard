# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Central configuration (env-driven)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    db_path: str = "data/company.db"
    database_url: str = ""         # full SQLAlchemy URL (e.g. postgresql+psycopg2://…); overrides db_path
    max_rows: int = 1000
    api_key: str = ""              # legacy single-key gate (kept for back-compat; user accounts preferred)
    embedder: str = "auto"         # auto | neural (fastembed) | hashing (offline)
    max_repairs: int = 2           # agent self-repair attempts on failed SQL
    audit_enabled: bool = True     # False => nothing retained, not even in memory

    # ---- user authentication (email + password accounts) ----
    auth_db_path: str = "data/auth.db"   # local SQLite store of users (hashed passwords) — separate from company data
    auth_database_url: str = ""          # full SQLAlchemy/Postgres URL for the user store; set this in prod so accounts persist across restarts
    auth_secret: str = ""                # HMAC token-signing key; if empty, a persistent random one is generated
    token_ttl_hours: int = 12            # how long a login session token stays valid
    admin_emails: str = ""               # comma-separated emails granted the 'admin' role on registration
    allow_registration: bool = True      # set False to lock signups (admin-provisioned accounts only)

    # LLM provider: "mock" (offline, here) or "openai_compat" (real, at deploy/Kaggle).
    # openai_compat works with ANY OpenAI-style endpoint: Groq, OpenAI, GitHub Models,
    # HF router, vLLM, or a Kaggle-hosted model exposed via a tunnel.
    llm_provider: str = "mock"
    llm_base_url: str = ""          # e.g. https://api.groq.com/openai/v1  (or your Kaggle tunnel)
    llm_api_key: str = ""
    llm_model: str = "llama-3.3-70b-versatile"


settings = Settings()
