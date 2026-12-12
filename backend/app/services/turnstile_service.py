"""Cloudflare Turnstile verification with hostname/action checks, expiry, and atomic replay prevention."""

from __future__ import annotations

import hashlib
import logging
import os
import uuid
from datetime import UTC, datetime
from threading import Lock
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings

_turnstile_logger = logging.getLogger("resolvanta.turnstile")

TURNSTILE_SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TURNSTILE_TEST_PREFIXES = (
    "1x00000000000000000000",
    "2x00000000000000000000",
    "3x00000000000000000000",
)

_replay_lock = Lock()
_USED_TOKENS: dict[str, float] = {}


class TurnstileVerificationError(ValueError):
    """Raised when Cloudflare Turnstile verification fails or is replayed/expired."""


def _prune_used_tokens(now_ts: float) -> None:
    expired = [k for k, exp in _USED_TOKENS.items() if exp <= now_ts]
    for k in expired:
        _USED_TOKENS.pop(k, None)


def _claim_token_once(token: str, ttl_seconds: int) -> None:
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now_ts = datetime.now(UTC).timestamp()
    with _replay_lock:
        _prune_used_tokens(now_ts)
        if digest in _USED_TOKENS:
            raise TurnstileVerificationError("Verification token has already been used.")
        _USED_TOKENS[digest] = now_ts + max(60, ttl_seconds)


def reset_turnstile_replay_cache() -> None:
    """Clear in-memory Turnstile replay cache (for isolated tests)."""
    with _replay_lock:
        _USED_TOKENS.clear()


def verify_turnstile_token(
    token: str | None,
    *,
    remote_ip: str | None = None,
    expected_action: str | None = None,
) -> dict[str, str]:
    """Validate a Cloudflare Turnstile token via Siteverify with strict replay, hostname, action, and age checks."""
    settings = get_settings()
    secret = (settings.TURNSTILE_SECRET_KEY or "").strip()
    site_key = (settings.TURNSTILE_SITE_KEY or "").strip()

    if settings.is_production:
        if not site_key or not secret or not settings.TURNSTILE_EXPECTED_ACTION.strip() or secret.startswith(TURNSTILE_TEST_PREFIXES) or site_key.startswith(TURNSTILE_TEST_PREFIXES):
            raise TurnstileVerificationError("Turnstile verification is misconfigured for production.")
    elif not secret:
        raise TurnstileVerificationError("Turnstile secret key is not configured.")

    clean_token = (token or "").strip()
    if not clean_token or len(clean_token) > 2048:
        raise TurnstileVerificationError("Human verification token is required.")

    _claim_token_once(clean_token, settings.TURNSTILE_TOKEN_MAX_AGE_SECONDS)

    try:
        resp = httpx.post(
            TURNSTILE_SITEVERIFY_URL,
            data={
                "secret": secret,
                "response": clean_token,
                "remoteip": remote_ip or "127.0.0.1",
                "idempotency_key": str(uuid.uuid4()),
            },
            timeout=5.0,
            trust_env=False,
        )
        if resp.status_code != 200:
            raise TurnstileVerificationError("Verification service unavailable; please retry.")
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise TurnstileVerificationError("Verification service unavailable; please retry.") from exc

    if not isinstance(data, dict) or data.get("success") is not True:
        raise TurnstileVerificationError("Human verification failed; please retry.")

    # Check challenge_ts age (expiry)
    challenge_ts = data.get("challenge_ts")
    if challenge_ts:
        try:
            issued = datetime.fromisoformat(str(challenge_ts))
            if issued.tzinfo is None:
                raise ValueError("Timezone required")
            age_seconds = (datetime.now(UTC) - issued).total_seconds()
            if age_seconds > min(300, settings.TURNSTILE_TOKEN_MAX_AGE_SECONDS) or age_seconds < -60:
                raise TurnstileVerificationError("Verification token has expired; please retry.")
        except ValueError as exc:
            raise TurnstileVerificationError("Invalid verification timestamp.") from exc
    else:
        raise TurnstileVerificationError("Missing verification timestamp.")

    # Check hostname (normalize URLs/quotes if provided; include Render's own external hostname)
    def _normalize_host(raw: str) -> str:
        val = raw.strip().strip('"').strip("'").lower()
        if not val:
            return ""
        if "://" in val:
            val = (urlparse(val).hostname or "").lower()
        else:
            val = val.split("/")[0].split(":")[0]
        return val.rstrip(".")

    allowed_hosts = {h for h in (_normalize_host(x) for x in settings.TURNSTILE_ALLOWED_HOSTNAMES.split(",")) if h}
    render_host = _normalize_host(os.environ.get("RENDER_EXTERNAL_HOSTNAME", ""))
    if settings.is_production and render_host:
        allowed_hosts.add(render_host)
    if not settings.is_production and secret.startswith(TURNSTILE_TEST_PREFIXES):
        allowed_hosts.add("example.com")
    returned_host = _normalize_host(str(data.get("hostname") or ""))
    if not returned_host or returned_host not in allowed_hosts:
        _turnstile_logger.warning(
            "Turnstile hostname mismatch: returned_host=%s allowed_hosts=%s",
            returned_host or "<empty>",
            sorted(allowed_hosts),
        )
        raise TurnstileVerificationError("Verification hostname mismatch.")

    # Check action
    target_action = (expected_action or settings.TURNSTILE_EXPECTED_ACTION or "").strip().strip('"').strip("'")
    returned_action = str(data.get("action") or "").strip()
    if target_action and returned_action != target_action and (returned_action or settings.is_production or not secret.startswith(TURNSTILE_TEST_PREFIXES)):
        _turnstile_logger.warning(
            "Turnstile action mismatch: returned_action=%s expected_action=%s",
            returned_action or "<empty>",
            target_action,
        )
        raise TurnstileVerificationError("Verification action mismatch.")

    return {"verified": "true", "hostname": returned_host, "action": returned_action or target_action}
