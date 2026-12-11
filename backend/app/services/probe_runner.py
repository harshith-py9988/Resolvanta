"""Isolated probe runner, typed diagnostic tool registry, abuse controls, cache, and queue interface.

Security boundary: this module has NO database session, NO config/settings import,
and NO access to API keys or application secrets. Outbound requests accept only a
Phase-1-validated target + DestinationTier and run with a scrubbed environment.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import ssl
import subprocess
import sys
import threading
import time
from abc import ABC, abstractmethod
from collections import defaultdict, deque
from collections.abc import Callable, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import Any
from urllib.parse import urljoin

import certifi
import httpx

CONNECT_TIMEOUT_SECONDS = 3.0
TOTAL_TIMEOUT_SECONDS = 10.0
MAX_STREAM_BYTES = 1_048_576  # 1 MB hard stream cap; body is discarded after inspection
MAX_REDIRECT_HOPS = 5
USER_AGENT = "ResolvantaDiagnostics/1.0"
DEFAULT_CACHE_TTL_SECONDS = 180  # 3 minutes (within 1-5 min policy window)
MAX_GLOBAL_PROBE_CONCURRENCY = 8

RUNNER_ALLOWED_ENV = frozenset({"PATH", "SYSTEMROOT", "COMSPEC", "TEMP", "TMP", "LANG", "LC_ALL"})
SAFE_HEADER_ALLOWLIST = (
    "content-type",
    "server",
    "cache-control",
    "x-frame-options",
    "strict-transport-security",
    "content-security-policy",
    "x-content-type-options",
    "referrer-policy",
    "retry-after",
)
SECURITY_AUDIT_HEADERS = (
    "strict-transport-security",
    "content-security-policy",
    "x-frame-options",
    "x-content-type-options",
    "referrer-policy",
)
_BOT_HEADER_HINTS = ("cf-mitigated", "x-captcha", "x-datadome", "x-akamai-bm")
_BOT_BODY_MARKERS = (
    b"captcha",
    b"cf-turnstile",
    b"hcaptcha",
    b"g-recaptcha",
    b"verify you are human",
    b"attention required! | cloudflare",
)


class ProbeRateLimitError(RuntimeError):
    """Raised when per-session, per-IP, per-domain, or global concurrency limits are exceeded."""

    def __init__(self, message: str, retry_after: int = 30) -> None:
        super().__init__(message)
        self.retry_after = max(1, int(retry_after))


@dataclass(frozen=True)
class ValidatedTarget:
    """Target descriptor passed across the isolation boundary after Phase 1 validation."""

    normalized_url: str
    host: str
    port: int
    resolved_ips: tuple[str, ...]
    tier: str = "guest_passive"


@dataclass(frozen=True)
class ToolSpec:
    """Typed diagnostic tool specification."""

    name: str
    description: str
    allowed_methods: tuple[str, ...]
    requires_http: bool = True


PROBE_TOOLS: dict[str, ToolSpec] = {
    "dns_lookup": ToolSpec(
        name="dns_lookup",
        description="Resolve public DNS A/AAAA records via Phase 1 validator.",
        allowed_methods=("GET",),
        requires_http=False,
    ),
    "tls_inspect": ToolSpec(
        name="tls_inspect",
        description="Inspect TLS version, cipher, issuer, and expiry against pinned IP.",
        allowed_methods=("GET",),
        requires_http=False,
    ),
    "http_probe": ToolSpec(
        name="http_probe",
        description="Bounded GET/HEAD probe returning status, whitelisted headers, and timings.",
        allowed_methods=("GET", "HEAD"),
        requires_http=True,
    ),
    "redirect_trace": ToolSpec(
        name="redirect_trace",
        description="Trace up to 5 validated redirect hops without storing response bodies.",
        allowed_methods=("GET", "HEAD"),
        requires_http=True,
    ),
    "header_audit": ToolSpec(
        name="header_audit",
        description="Audit whitelisted transport and security response headers.",
        allowed_methods=("HEAD", "GET"),
        requires_http=True,
    ),
}


def scrub_environment(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return a scrubbed environment containing only non-secret OS runtime variables."""
    source = os.environ if env is None else env
    return {k: str(v) for k, v in source.items() if k.upper() in RUNNER_ALLOWED_ENV}


def _execute_request(request):
    if request["kind"] == "tls":
        return _tool_tls_inspect(ValidatedTarget(**request["target"]))
    status, headers, size, snippet, location = _pinned_stream_evidence(request["method"], request["validated"])
    return status, headers, size, snippet.decode("latin1"), location


def _worker_request(request):
    """Pass only one approved connection over stdin. Keep credentials out of the child."""
    try:
        result = subprocess.run(
            [sys.executable, "-I", __file__], input=json.dumps(request), text=True,
            capture_output=True, env=scrub_environment(), timeout=TOTAL_TIMEOUT_SECONDS, check=True,
        )
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise ValueError("Diagnostic connection failed or timed out.") from exc


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _tier_value(tier: Any) -> str:
    return tier.value if isinstance(tier, Enum) else str(tier or "guest_passive")


def _enforce_guest_method(method: str, tier: Any) -> str:
    clean = (method or "GET").upper().strip()
    tier_str = _tier_value(tier)
    if tier_str in ("guest_passive", "guest_challenged") and clean not in ("GET", "HEAD"):
        raise ValueError("Only GET and HEAD methods are permitted at guest tier.")
    if clean not in ("GET", "HEAD"):
        raise ValueError("Only read-only GET and HEAD methods are permitted.")
    return clean


def classify_http_outcome(
    status_code: int,
    headers: Mapping[str, str],
    body_snippet: bytes = b"",
) -> tuple[str, str]:
    """Classify HTTP status/headers/snippet; never attempt to evade bot protection."""
    lower_headers = {str(k).lower(): str(v).lower() for k, v in headers.items()}
    snippet_lower = body_snippet[:8192].lower()
    if any(h in lower_headers for h in _BOT_HEADER_HINTS) or any(marker in snippet_lower for marker in _BOT_BODY_MARKERS):
        return "reachable_bot_protected", "reachable but bot-protected"
    if status_code in (403, 429):
        return "reachable_bot_protected", "reachable but bot-protected"
    if status_code < 400:
        return "pass", "Healthy"
    if status_code < 500:
        return "fail", "HTTP 4xx"
    return "fail", "HTTP 5xx"


def classify_outcome_state(
    status_code: int,
    headers: Mapping[str, str],
    body_snippet: bytes = b"",
) -> str:
    """Return granular reachability state: reachable, access_denied, rate_limited, bot_challenge_suspected."""
    lower_headers = {str(k).lower(): str(v).lower() for k, v in headers.items()}
    snippet_lower = body_snippet[:8192].lower()
    if any(h in lower_headers for h in _BOT_HEADER_HINTS) or any(marker in snippet_lower for marker in _BOT_BODY_MARKERS):
        return "bot_challenge_suspected"
    if status_code == 429:
        return "rate_limited"
    if status_code == 403:
        return "access_denied"
    if status_code < 500:
        return "reachable"
    return "unavailable"


def _pinned_stream_evidence(
    method: str,
    validated: tuple[str, str, int, list[str]],
) -> tuple[int, dict[str, str], int, bytes, str | None]:
    """Stream up to MAX_STREAM_BYTES via pinned IP with strict timeouts, no cookies, fixed UA."""
    normalized, host, _port, ips = validated
    origin = httpx.URL(normalized)
    authority = origin.netloc.decode("ascii")
    timeout = httpx.Timeout(TOTAL_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)
    headers = {
        "Host": authority,
        "Accept-Encoding": "identity",
        "User-Agent": USER_AGENT,
    }

    with (
        httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False, cookies=None) as client,
        client.stream(
            method,
            origin.copy_with(host=ips[0]),
            headers=headers,
            extensions={"sni_hostname": host},
        ) as response,
    ):
        if response.headers.get("content-encoding", "identity").lower() != "identity":
            raise ValueError("Encoded diagnostic response is unsupported.")
        total_read = 0
        snippet = bytearray()
        for chunk in response.iter_raw(chunk_size=8192):
            remaining = MAX_STREAM_BYTES - total_read
            if remaining <= 0:
                break
            piece = chunk[:remaining]
            total_read += len(piece)
            if len(snippet) < 8192:
                snippet.extend(piece[: 8192 - len(snippet)])
            if total_read >= MAX_STREAM_BYTES:
                break
        safe_headers = {
            k: response.headers.get(k)
            for k in SAFE_HEADER_ALLOWLIST
            if response.headers.get(k) and k.lower() not in ("cookie", "set-cookie")
        }
        return response.status_code, safe_headers, total_read, bytes(snippet), response.headers.get("location")


class ProbeAbuseGuard:
    """In-memory per-session, per-IP, per-domain rate limiter + global concurrency cap."""

    def __init__(
        self,
        session_limit: int = 20,
        ip_limit: int = 30,
        domain_limit: int = 15,
        window_seconds: int = 60,
        max_concurrency: int = MAX_GLOBAL_PROBE_CONCURRENCY,
    ) -> None:
        self.session_limit = session_limit
        self.ip_limit = ip_limit
        self.domain_limit = domain_limit
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._sem = threading.BoundedSemaphore(max(1, max_concurrency))

    def _check_bucket(self, key: str, limit: int, now: float) -> tuple[bool, int]:
        bucket = self._hits[key]
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
            return False, retry
        bucket.append(now)
        return True, 0

    def check_rate_limits(
        self,
        *,
        session_id: str | None = None,
        client_ip: str | None = None,
        target_domain: str | None = None,
    ) -> None:
        now = time.monotonic()
        with self._lock:
            checks = [
                (f"sess:{session_id}", self.session_limit, "Guest session probe rate limit reached.")
                if session_id
                else None,
                (f"ip:{client_ip}", self.ip_limit, "Client IP probe rate limit reached.")
                if client_ip
                else None,
                (f"dom:{target_domain}", self.domain_limit, "Target domain probe rate limit reached.")
                if target_domain
                else None,
            ]
            for item in checks:
                if item is None:
                    continue
                key, limit, msg = item
                allowed, retry = self._check_bucket(key, limit, now)
                if not allowed:
                    raise ProbeRateLimitError(msg, retry_after=retry)

    @contextmanager
    def concurrency_slot(self, timeout: float = 0.25):
        acquired = self._sem.acquire(timeout=timeout)
        if not acquired:
            raise ProbeRateLimitError("Global probe concurrency limit reached.", retry_after=5)
        try:
            yield
        finally:
            self._sem.release()

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


class ProbeResultCache:
    """Short-lived (1-5 min) structured evidence cache; never caches page bodies."""

    def __init__(self, ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS, max_entries: int = 256) -> None:
        self.ttl_seconds = max(60, min(300, int(ttl_seconds)))
        self.max_entries = max(16, int(max_entries))
        self._entries: dict[tuple[str, str, str, str], tuple[float, dict[str, Any]]] = {}
        self._lock = threading.Lock()

    def get(self, tool_name: str, normalized_url: str, tier: str, method: str) -> dict[str, Any] | None:
        key = (tool_name, normalized_url, tier, method.upper())
        now = time.monotonic()
        with self._lock:
            item = self._entries.get(key)
            if not item:
                return None
            expires_at, payload = item
            if now >= expires_at:
                self._entries.pop(key, None)
                return None
            cached = dict(payload)
            cached["cached"] = True
            return cached

    def set(self, tool_name: str, normalized_url: str, tier: str, method: str, payload: dict[str, Any]) -> None:
        if "body" in payload or "raw_body" in payload or "html" in payload:
            raise ValueError("Probe cache refuses to store response bodies.")
        key = (tool_name, normalized_url, tier, method.upper())
        now = time.monotonic()
        with self._lock:
            if len(self._entries) >= self.max_entries:
                oldest_key = min(self._entries, key=lambda k: self._entries[k][0])
                self._entries.pop(oldest_key, None)
            clean = dict(payload)
            clean.pop("cached", None)
            self._entries[key] = (now + self.ttl_seconds, clean)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


class ProbeQueue(ABC):
    """Abstract async probe queue interface (replaceable by Redis-backed worker later)."""

    @abstractmethod
    async def enqueue(
        self,
        *,
        tool_name: str,
        url: str,
        tier: str = "guest_passive",
        method: str = "GET",
        session_id: str | None = None,
        client_ip: str | None = None,
    ) -> dict[str, Any]:
        """Queue and execute a validated probe tool call."""


class InProcessProbeQueue(ProbeQueue):
    """In-process async queue bounded by concurrency semaphore and abuse guard."""

    def __init__(
        self,
        *,
        validator: Callable[[str, Any], tuple[str, str, int, list[str]]],
        guard: ProbeAbuseGuard | None = None,
        cache: ProbeResultCache | None = None,
        max_async_workers: int = MAX_GLOBAL_PROBE_CONCURRENCY,
    ) -> None:
        self._validator = validator
        self._guard = guard or ProbeAbuseGuard()
        self._cache = cache or ProbeResultCache()
        self._sem = asyncio.Semaphore(max(1, max_async_workers))

    async def enqueue(
        self,
        *,
        tool_name: str,
        url: str,
        tier: str = "guest_passive",
        method: str = "GET",
        session_id: str | None = None,
        client_ip: str | None = None,
    ) -> dict[str, Any]:
        async with self._sem:
            return await asyncio.to_thread(
                run_isolated_probe,
                tool_name=tool_name,
                url=url,
                validator=self._validator,
                tier=tier,
                method=method,
                session_id=session_id,
                client_ip=client_ip,
                guard=self._guard,
                cache=self._cache,
            )


default_probe_guard = ProbeAbuseGuard()
default_probe_cache = ProbeResultCache()


def run_isolated_probe(
    *,
    tool_name: str,
    url: str,
    validator: Callable[..., tuple[str, str, int, list[str]]],
    tier: Any = "guest_passive",
    method: str = "GET",
    session_id: str | None = None,
    client_ip: str | None = None,
    guard: ProbeAbuseGuard | None = None,
    cache: ProbeResultCache | None = None,
) -> dict[str, Any]:
    """Execute a typed probe tool inside an isolated, scrubbed-env runner."""
    if tool_name not in PROBE_TOOLS:
        raise ValueError(f"Unknown probe tool '{tool_name}'.")
    tier_str = _tier_value(tier)
    clean_method = _enforce_guest_method(method, tier_str)
    spec = PROBE_TOOLS[tool_name]
    if clean_method not in spec.allowed_methods:
        raise ValueError(f"Method '{clean_method}' not allowed for tool '{tool_name}'.")

    validated = validator(url, tier) if _accepts_two_args(validator) else validator(url)
    normalized, host, port, ips = validated
    target = ValidatedTarget(
        normalized_url=normalized,
        host=host,
        port=port,
        resolved_ips=tuple(ips),
        tier=tier_str,
    )

    active_guard = guard or default_probe_guard
    active_guard.check_rate_limits(session_id=session_id, client_ip=client_ip, target_domain=target.host)

    active_cache = cache or default_probe_cache
    cache_key = json.dumps([session_id, target.normalized_url])
    cached = active_cache.get(tool_name, cache_key, target.tier, clean_method)
    if cached is not None:
        return cached

    with active_guard.concurrency_slot():
        if tool_name == "dns_lookup":
            result = _tool_dns_lookup(target)
        elif tool_name == "tls_inspect":
            result = _worker_request({"kind": "tls", "target": asdict(target)})
        elif tool_name == "http_probe":
            result = _tool_http_probe(target, validator, tier, clean_method)
        elif tool_name == "redirect_trace":
            result = _tool_redirect_trace(target, validator, tier, clean_method)
        else:
            result = _tool_header_audit(target, validator, tier)

    active_cache.set(tool_name, cache_key, target.tier, clean_method, result)
    return result


def _accepts_two_args(fn: Callable[..., Any]) -> bool:
    import inspect

    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return False
    params = list(sig.parameters.values())
    return len(params) >= 2 or any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)


def _tool_dns_lookup(target: ValidatedTarget) -> dict[str, Any]:
    ips = list(target.resolved_ips)
    return {
        "check": "dns_lookup",
        "mode": "Live",
        "status": "pass",
        "host": target.host,
        "port": target.port,
        "resolved_ips": ips,
        "latency_ms": 1,
        "timestamp": _now_iso(),
        "evidence": f"Resolved {target.host} to {', '.join(ips[:4])}.",
        "limitations": "Uses local system resolver; DNSSEC chain not independently verified.",
    }


def _tool_tls_inspect(target: ValidatedTarget) -> dict[str, Any]:
    started = time.perf_counter()
    if not target.normalized_url.startswith("https://"):
        return {
            "check": "tls_inspect",
            "mode": "Live",
            "status": "skipped",
            "latency_ms": 0,
            "timestamp": _now_iso(),
            "evidence": "Target uses HTTP; TLS certificate check skipped.",
            "limitations": "Plain HTTP does not provide transport encryption.",
        }
    target_ip = target.resolved_ips[0]
    ctx = ssl.create_default_context(cafile=certifi.where())
    af = socket.AF_INET6 if ":" in target_ip else socket.AF_INET
    with socket.socket(af, socket.SOCK_STREAM) as raw_sock:
        raw_sock.settimeout(CONNECT_TIMEOUT_SECONDS)
        raw_sock.connect((target_ip, target.port))
        raw_sock.settimeout(TOTAL_TIMEOUT_SECONDS)
        with ctx.wrap_socket(raw_sock, server_hostname=target.host) as tls_sock:
            cert = tls_sock.getpeercert() or {}
            tls_ver = tls_sock.version()
            cipher = tls_sock.cipher()
    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    not_after = cert.get("notAfter")
    days_remaining = None
    if not_after:
        exp_dt = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=UTC)
        days_remaining = (exp_dt - datetime.now(UTC)).days
    subject = dict(x[0] for x in cert.get("subject", ()))
    issuer = dict(x[0] for x in cert.get("issuer", ()))
    return {
        "check": "tls_inspect",
        "mode": "Live",
        "status": "pass",
        "host": target.host,
        "connected_ip": target_ip,
        "tls_version": tls_ver,
        "cipher": cipher[0] if cipher else None,
        "subject_cn": subject.get("commonName"),
        "issuer_o": issuer.get("organizationName") or issuer.get("commonName"),
        "not_after": not_after,
        "days_remaining": days_remaining,
        "latency_ms": latency_ms,
        "timestamp": _now_iso(),
        "evidence": f"Valid {tls_ver} certificate for {subject.get('commonName', target.host)}; expires in {days_remaining} day(s).",
        "limitations": "OCSP/CRL revocation stapling is not checked offline.",
    }


def _follow_validated_redirects(
    initial_target: ValidatedTarget,
    validator: Callable[..., tuple[str, str, int, list[str]]],
    tier: Any,
    method: str,
) -> tuple[tuple[str, str, int, list[str]], int, dict[str, str], int, bytes, list[dict[str, Any]]]:
    redirects: list[dict[str, Any]] = []
    current_url = initial_target.normalized_url
    for hop in range(MAX_REDIRECT_HOPS + 1):
        validated = validator(current_url, tier) if _accepts_two_args(validator) else validator(current_url)
        normalized = validated[0]
        status_code, safe_headers, bytes_read, preview, loc_header = _worker_request(
            {"kind": "http", "method": method, "validated": validated}
        )
        snippet = preview.encode("latin1")
        if 300 <= status_code < 400 and loc_header:
            loc = urljoin(normalized, loc_header)
            redirects.append({"hop": hop + 1, "from": normalized, "status": status_code, "to": loc})
            if hop >= MAX_REDIRECT_HOPS:
                raise ValueError("Not a public destination")
            current_url = loc
            continue
        return validated, status_code, safe_headers, bytes_read, snippet, redirects
    raise ValueError("Not a public destination")


def _tool_http_probe(
    target: ValidatedTarget,
    validator: Callable[..., tuple[str, str, int, list[str]]],
    tier: Any,
    method: str,
) -> dict[str, Any]:
    started = time.perf_counter()
    validated, status_code, safe_headers, bytes_read, snippet, redirects = _follow_validated_redirects(
        target, validator, tier, method
    )
    normalized, host, _, ips = validated
    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    status_label, category = classify_http_outcome(status_code, safe_headers, snippet)
    outcome_state = classify_outcome_state(status_code, safe_headers, snippet)
    return {
        "check": "http_probe",
        "mode": "Live",
        "status": status_label,
        "outcome_state": outcome_state,
        "category": category,
        "url": normalized,
        "host": host,
        "resolved_ip": ips[0],
        "status_code": status_code,
        "latency_ms": latency_ms,
        "bytes_read": bytes_read,
        "headers": safe_headers,
        "redirects": redirects,
        "timestamp": _now_iso(),
        "evidence": f"HTTP {status_code} ({category}) from {host} ({ips[0]}) in {latency_ms}ms.",
        "limitations": "Stream capped at 1MB and discarded; no cookies, no JS, fixed User-Agent.",
    }


def _tool_redirect_trace(
    target: ValidatedTarget,
    validator: Callable[..., tuple[str, str, int, list[str]]],
    tier: Any,
    method: str,
) -> dict[str, Any]:
    started = time.perf_counter()
    validated, status_code, safe_headers, _, snippet, redirects = _follow_validated_redirects(
        target, validator, tier, method
    )
    normalized, host, _, ips = validated
    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    status_label, category = classify_http_outcome(status_code, safe_headers, snippet)
    return {
        "check": "redirect_trace",
        "mode": "Live",
        "status": status_label,
        "category": category,
        "final_url": normalized,
        "host": host,
        "resolved_ip": ips[0],
        "final_status_code": status_code,
        "hop_count": len(redirects),
        "redirects": redirects,
        "latency_ms": latency_ms,
        "timestamp": _now_iso(),
        "evidence": f"Traced {len(redirects)} redirect hop(s) to {normalized} -> HTTP {status_code} ({category}).",
        "limitations": f"Capped at {MAX_REDIRECT_HOPS} redirect hops; every hop re-validated.",
    }


def _tool_header_audit(
    target: ValidatedTarget,
    validator: Callable[..., tuple[str, str, int, list[str]]],
    tier: Any,
) -> dict[str, Any]:
    started = time.perf_counter()
    validated = validator(target.normalized_url, tier) if _accepts_two_args(validator) else validator(target.normalized_url)
    status_code, safe_headers, _, _, _ = _worker_request({"kind": "http", "method": "HEAD", "validated": validated})
    if status_code == 405:
        status_code, safe_headers, _, _, _ = _worker_request({"kind": "http", "method": "GET", "validated": validated})
    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    present = [h for h in SECURITY_AUDIT_HEADERS if h in {k.lower() for k in safe_headers}]
    missing = [h for h in SECURITY_AUDIT_HEADERS if h not in present]
    return {
        "check": "header_audit",
        "mode": "Live",
        "status": "pass" if status_code < 400 else "fail",
        "url": validated[0],
        "host": validated[1],
        "status_code": status_code,
        "headers": safe_headers,
        "present_security_headers": present,
        "missing_security_headers": missing,
        "latency_ms": latency_ms,
        "timestamp": _now_iso(),
        "evidence": f"Audited {len(present)}/{len(SECURITY_AUDIT_HEADERS)} security headers on HTTP {status_code}.",
        "limitations": "Only whitelisted headers inspected; response body discarded.",
    }

if __name__ == "__main__":
    print(json.dumps(_execute_request(json.load(sys.stdin))))
