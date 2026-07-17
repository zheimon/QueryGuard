# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Signed, expiring session tokens — standard library only.

A token is `base64url(payload) . base64url(HMAC-SHA256(payload, secret))`, i.e. the
same construction as a JWT (HS256) without pulling in a dependency. The signature is
verified in constant time and the `exp` claim is enforced, so a token cannot be forged
or replayed after it expires.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def issue(secret: str, email: str, role: str, ttl_seconds: int) -> str:
    payload = {"sub": email, "role": role, "exp": int(time.time()) + int(ttl_seconds)}
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64e(hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify(secret: str, token: str) -> dict | None:
    """Return the payload dict if the token is authentic and unexpired, else None."""
    try:
        body, sig = token.split(".", 1)
        expected = _b64e(hmac.new(secret.encode("utf-8"), body.encode("ascii"),
                                  hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(_b64d(body))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None
