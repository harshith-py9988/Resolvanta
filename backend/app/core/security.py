"""Security utilities: Argon2id hashing, session tokens, rate limiting, CSRF, and headers."""

import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from collections import defaultdict, deque
from collections.abc import Callable
from threading import Lock
from urllib.parse import urlparse, urlsplit, urlunsplit

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings

_ph = PasswordHasher()

_SECRET_PATTERNS = (
    re.compile(r"(Bearer\s+[0-9A-Za-z\-_.]{10,})", re.IGNORECASE),
    re.compile(r"([a-zA-Z0-9+.\-]+://[^:\s]+:)([^@\s]+)(@)"),
    re.compile(r"\b(?:sk|or|AIza)[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
)

DANGEROUS_CSV_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def generate_session_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hex_hash) for secure session storage."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_session_token(raw)


def hash_session_token(raw_token: str) -> str:
    """Hash a session token with SHA-256 before storing or querying in DB."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def derive_csrf_token(token_hash: str) -> str:
    """Derive a session-bound CSRF token using HMAC-SHA256."""
    settings = get_settings()
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        token_hash.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_csrf_token(raw_session_token: str, provided_csrf: str) -> bool:
    """Constant-time verification of session-bound CSRF token."""
    if not raw_session_token or len(provided_csrf) != 64 or not provided_csrf.isascii():
        return False
    expected = derive_csrf_token(hash_session_token(raw_session_token))
    return hmac.compare_digest(expected, provided_csrf)


def redact_secrets(text: str) -> str:
    """Redact credentials, API keys, bearer tokens, and emails from log/error strings."""
    out = str(text or "")
    for pat in _SECRET_PATTERNS:
        if pat.groups == 3:
            out = pat.sub(r"\1[REDACTED]\3", out)
        else:
            out = pat.sub("[REDACTED]", out)
    return out


def strip_url_query_fragment(url: str) -> str:
    """Strip query strings and fragments before storing or logging URLs."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
        if not parts.scheme and not parts.netloc:
            return raw.split("?", 1)[0].split("#", 1)[0]
        return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", "", ""))
    except ValueError:
        return raw.split("?", 1)[0].split("#", 1)[0]


def hash_client_ip(ip: str, ttl_seconds: int = 3600) -> str:
    """Hash client IP with a rotating short-TTL bucket so raw IPs are not retained."""
    settings = get_settings()
    bucket = int(time.time() // max(60, ttl_seconds))
    msg = f"{bucket}:{ip or 'unknown'}".encode()
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:16]


def sanitize_csv_cell(value: object) -> object:
    """Prevent spreadsheet formula injection in exported CSV files."""
    if isinstance(value, str) and (value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(DANGEROUS_CSV_PREFIXES)):
        return "'" + value
    return value


def verify_production_config() -> None:
    """Fail closed if insecure settings are active in production."""
    settings = get_settings()
    if not settings.is_production:
        return
    if settings.ENABLE_DOCS:
        raise RuntimeError("Refusing to start in production with ENABLE_DOCS=true")
    if settings.DEBUG:
        raise RuntimeError("Refusing to start in production with DEBUG=true")
    if not settings.SECURE_COOKIES:
        raise RuntimeError("Refusing to start in production with SECURE_COOKIES=false")
    if "*" in settings.cors_origins_list:
        raise RuntimeError("Refusing to start in production with wildcard CORS")
    if "dev-only" in settings.SECRET_KEY or len(settings.SECRET_KEY) < 32:
        raise RuntimeError("Refusing to start in production with weak SECRET_KEY")


class SlidingWindowRateLimiter:
    """In-memory sliding window rate limiter for login and API endpoints."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._windows: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        with self._lock:
            now = time.monotonic()
            cutoff = now - window_seconds
            dq = self._windows[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(dq[0] + window_seconds - now))
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._windows.clear()


rate_limiter = SlidingWindowRateLimiter()


def extract_client_ip(request: Request) -> str:
    """Use the connection peer for local rate limits."""
    if request.client and request.client.host:
        return request.client.host
    return "127.0.0.1"


def is_valid_csrf_origin(request: Request) -> bool:
    """Verify exact Origin/Referer (scheme + host + port) on state-changing requests."""
    if request.method.upper() not in ("POST", "PUT", "PATCH", "DELETE"):
        return True

    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    settings = get_settings()
    allowed_origins = set(settings.cors_origins_list)
    if not origin and not referer:
        # Allow pre-auth login/guest-init or requests carrying a session/guest cookie (verified by X-CSRF-Token).
        return (
            request.url.path in ("/api/auth/login", "/api/guest/session", "/api/ai/chat")
            or bool(request.cookies.get(settings.SESSION_COOKIE_NAME))
            or bool(request.cookies.get("resolvanta_guest"))
        )

    for header_val in (origin, referer):
        if not header_val:
            continue
        parsed = urlparse(header_val)
        header_origin = f"{parsed.scheme}://{parsed.netloc}".lower() if parsed.scheme and parsed.netloc else ""
        if header_origin not in {o.lower() for o in allowed_origins}:
            return False

    return True


_http_logger = logging.getLogger("resolvanta.http")


class SecurityMiddleware(BaseHTTPMiddleware):
    """Enforces security headers, path traversal checks, request correlation, and CSRF protection."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        started = time.perf_counter()
        raw_req_id = request.headers.get("x-request-id", "")
        request_id = (
            raw_req_id
            if raw_req_id and len(raw_req_id) <= 32 and re.fullmatch(r"[A-Za-z0-9\-_]+", raw_req_id)
            else secrets.token_hex(8)
        )
        request.state.request_id = request_id

        raw_path = request.url.path.lower()
        if ".." in raw_path or "\x00" in raw_path:
            return JSONResponse(status_code=400, content={"detail": "Invalid request path.", "request_id": request_id})

        settings = get_settings()
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            length = request.headers.get("content-length")
            limit = settings.MAX_REQUEST_BODY_BYTES
            if length and (len(length) > 16 or not length.isascii() or not length.isdigit()):
                return JSONResponse(status_code=400, content={"detail": "Invalid content length."})
            if length and int(length) > limit:
                return JSONResponse(status_code=413, content={"detail": "Request payload too large."})
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > limit:
                    return JSONResponse(status_code=413, content={"detail": "Request payload too large."})
                body.extend(chunk)
            # Starlette replays the cached body to downstream request parsers.
            request._body = bytes(body)

        if not is_valid_csrf_origin(request):
            return JSONResponse(status_code=403, content={"detail": "CSRF origin validation failed."})

        if request.method.upper() in ("POST", "PUT", "PATCH", "DELETE"):
            raw_token = request.cookies.get(settings.SESSION_COOKIE_NAME) or request.cookies.get("resolvanta_guest")
            if raw_token:
                provided_csrf = request.headers.get("x-csrf-token", "")
                if not verify_csrf_token(raw_token, provided_csrf):
                    return JSONResponse(status_code=403, content={"detail": "Invalid or missing CSRF token."})

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' https://challenges.cloudflare.com; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
            "frame-src https://challenges.cloudflare.com; "
            "connect-src 'self' https://challenges.cloudflare.com; frame-ancestors 'none'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Request-ID"] = request_id
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        _http_logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": strip_url_query_fragment(request.url.path),
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            )
        )
        return response
