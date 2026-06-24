from __future__ import annotations

import os
import httpx
from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import jwt, jwk, JWTError

_bearer = HTTPBearer()
_jwks_cache: dict | None = None


def _get_jwks_url() -> str:
    url = os.environ.get("CLERK_JWKS_URL")
    if not url:
        raise RuntimeError("CLERK_JWKS_URL environment variable is not set")
    return url


def _fetch_jwks() -> dict:
    global _jwks_cache
    if _jwks_cache is None:
        resp = httpx.get(_get_jwks_url(), timeout=5.0)
        resp.raise_for_status()
        _jwks_cache = resp.json()
    return _jwks_cache


def get_current_user_id(
    creds: HTTPAuthorizationCredentials = Security(_bearer),
) -> str:
    token = creds.credentials
    try:
        headers = jwt.get_unverified_headers(token)
    except JWTError:
        raise HTTPException(status_code=401, detail={"error": "Invalid token", "code": "INVALID_TOKEN"})

    kid = headers.get("kid")
    try:
        jwks = _fetch_jwks()
    except RuntimeError:
        raise  # propagate config errors (missing CLERK_JWKS_URL) as 500
    except Exception:
        raise HTTPException(status_code=401, detail={"error": "Could not fetch JWKS", "code": "JWKS_FETCH_FAILED"})

    key_data = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
    if key_data is None:
        # Re-fetch once in case keys were rotated
        global _jwks_cache
        _jwks_cache = None
        try:
            jwks = _fetch_jwks()
        except Exception:
            raise HTTPException(status_code=401, detail={"error": "Could not fetch JWKS", "code": "JWKS_FETCH_FAILED"})
        key_data = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
        if key_data is None:
            raise HTTPException(status_code=401, detail={"error": "Unknown token key", "code": "UNKNOWN_KID"})

    try:
        public_key = jwk.construct(key_data)
        payload = jwt.decode(token, public_key, algorithms=["RS256"])
        sub = payload.get("sub")
        if not sub:
            raise HTTPException(status_code=401, detail={"error": "Token missing sub claim", "code": "MISSING_SUB"})
        return sub
    except JWTError:
        raise HTTPException(status_code=401, detail={"error": "Invalid token", "code": "INVALID_TOKEN"})


def verify_token(token: str) -> str:
    """Verify a raw JWT string and return the Clerk user_id (sub claim).

    Raises HTTPException(401) on any validation failure.
    Used by WebSocket endpoints where Security(HTTPBearer()) can't read headers.
    """
    try:
        headers = jwt.get_unverified_headers(token)
    except JWTError:
        raise HTTPException(status_code=401, detail={"error": "Invalid token", "code": "INVALID_TOKEN"})

    kid = headers.get("kid")
    try:
        jwks = _fetch_jwks()
    except RuntimeError:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail={"error": "Could not fetch JWKS", "code": "JWKS_FETCH_FAILED"})

    key_data = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
    if key_data is None:
        global _jwks_cache
        _jwks_cache = None
        try:
            jwks = _fetch_jwks()
        except Exception:
            raise HTTPException(status_code=401, detail={"error": "Could not fetch JWKS", "code": "JWKS_FETCH_FAILED"})
        key_data = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
        if key_data is None:
            raise HTTPException(status_code=401, detail={"error": "Unknown token key", "code": "UNKNOWN_KID"})

    try:
        public_key = jwk.construct(key_data)
        payload = jwt.decode(token, public_key, algorithms=["RS256"])
        sub = payload.get("sub")
        if not sub:
            raise HTTPException(status_code=401, detail={"error": "Token missing sub claim", "code": "MISSING_SUB"})
        return sub
    except JWTError:
        raise HTTPException(status_code=401, detail={"error": "Invalid token", "code": "INVALID_TOKEN"})
