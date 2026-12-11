"""SSRF-proof live website diagnostics (DNS, HTTP, TLS) and isolated private-lab probes."""

import importlib.util
import ipaddress
import json
import re
import secrets
import socket
import ssl
import time
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any
from urllib.parse import urljoin, urlparse

import certifi
import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.models import DiagnosticRun, MonitoredService
from app.services.probe_runner import (
    CONNECT_TIMEOUT_SECONDS,
    MAX_STREAM_BYTES,
    TOTAL_TIMEOUT_SECONDS,
    USER_AGENT,
    classify_http_outcome,
    classify_outcome_state,
    run_isolated_probe,
)

ALLOWED_LAB_PORTS = {8102, 8103, 8106, 8107, 8108, 8113}
MAX_REDIRECT_HOPS = 5
MAX_URL_LENGTH = 512
MAX_BODY_BYTES = 65536
PUBLIC_BLOCK_MESSAGE = "Not a public destination"
CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")
SAFE_HEADER_ALLOWLIST = ("content-type", "server", "cache-control", "x-frame-options", "strict-transport-security")


class DestinationTier(str, Enum):
    """Access tier for public destination diagnostics."""

    guest_passive = "guest_passive"
    guest_challenged = "guest_challenged"
    authorized = "authorized"


class DestinationBlockedError(ValueError):
    """Raised when a target fails SSRF, denylist, or protocol validation."""


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _is_numeric_or_obfuscated_ip(host: str) -> bool:
    """Reject raw IP literals plus decimal, octal, and hex IPv4 encodings."""
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    if re.fullmatch(r"\d+", host) or re.fullmatch(r"0x[0-9a-f]+", host, re.IGNORECASE):
        return True
    parts = host.split(".")
    return bool(parts and all(re.fullmatch(r"(?:0x[0-9a-f]+|0[0-7]*|[1-9]\d*)", p, re.IGNORECASE) for p in parts))


def _is_strictly_public_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if isinstance(ip, ipaddress.IPv4Address) and ip in CGNAT_NETWORK:
        return False
    return bool(
        ip.is_global
        and not ip.is_private
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_multicast
        and not ip.is_reserved
        and not ip.is_unspecified
        and not getattr(ip, "is_site_local", False)
    )


def validate_public_url(
    url: str,
    tier: DestinationTier = DestinationTier.guest_passive,
) -> tuple[str, str, int, list[str]]:
    """Validate URL scheme, credentials, length, IDN, denylist, and resolved public IPs (fail closed)."""
    _ = DestinationTier(tier)
    raw = (url or "").strip()
    if not raw or len(raw) > MAX_URL_LENGTH:
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE)
    if "://" not in raw and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", raw):
        raw = f"https://{raw}"
    if len(raw) > MAX_URL_LENGTH:
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE)
    try:
        parsed = urlparse(raw)
        explicit_port = parsed.port
    except ValueError as exc:
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE) from exc
    if parsed.scheme.lower() not in ("http", "https"):
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE)
    if parsed.username or parsed.password or "@" in (parsed.netloc or ""):
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE)
    raw_host = (parsed.hostname or "").strip().rstrip(".")
    if not raw_host:
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE)

    try:
        host = raw_host.encode("idna").decode("ascii").lower().rstrip(".")
    except UnicodeError as exc:
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE) from exc
    if not re.fullmatch(r"[a-z0-9.-]{1,253}", host) or _is_numeric_or_obfuscated_ip(host):
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE)

    port = explicit_port if explicit_port is not None else (443 if parsed.scheme.lower() == "https" else 80)
    if port not in (80, 443):
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE)

    settings = get_settings()
    denylist = {h.strip().lower().rstrip(".") for h in settings.DIAGNOSTICS_DENYLIST.split(",") if h.strip()}
    if host in denylist or host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE)

    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE) from exc

    resolved_ips: list[str] = []
    for info in infos:
        ip_str = info[4][0]
        if not _is_strictly_public_ip(ip_str):
            raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE)
        if ip_str not in resolved_ips:
            resolved_ips.append(ip_str)

    if not resolved_ips:
        raise DestinationBlockedError(PUBLIC_BLOCK_MESSAGE)

    clean_path = parsed.path or "/"
    normalized = f"{parsed.scheme.lower()}://{host}" + (f":{parsed.port}" if parsed.port else "") + clean_path
    if parsed.query:
        normalized += f"?{parsed.query}"
    return normalized, host, port, resolved_ips


def run_dns_check(url: str) -> dict[str, Any]:
    """Perform live DNS resolution against an authorized public hostname."""
    started = time.perf_counter()
    try:
        _, host, port, ips = validate_public_url(url)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        return {
            "check": "dns_lookup",
            "mode": "Live",
            "status": "pass",
            "host": host,
            "port": port,
            "resolved_ips": ips,
            "latency_ms": latency_ms,
            "timestamp": _now_iso(),
            "evidence": f"Resolved {host} to {', '.join(ips[:4])} in {latency_ms}ms.",
            "limitations": "Uses local system resolver; DNSSEC chain not independently verified.",
        }
    except DestinationBlockedError as exc:
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        return {
            "check": "dns_lookup",
            "mode": "Live",
            "status": "blocked_or_failed",
            "resolved_ips": [],
            "latency_ms": latency_ms,
            "timestamp": _now_iso(),
            "evidence": str(exc),
            "limitations": "Target failed destination authorization or DNS resolution.",
        }


def run_tls_check(url: str) -> dict[str, Any]:
    """Validate TLS certificate by connecting directly to the validated public IP (anti-rebinding)."""
    started = time.perf_counter()
    try:
        normalized, host, port, ips = validate_public_url(url)
        if not normalized.startswith("https://"):
            return {
                "check": "tls_inspect",
                "mode": "Live",
                "status": "skipped",
                "latency_ms": 0,
                "timestamp": _now_iso(),
                "evidence": "Target uses HTTP; TLS certificate check skipped.",
                "limitations": "Plain HTTP does not provide transport encryption.",
            }
        target_ip = ips[0]
        if not _is_strictly_public_ip(target_ip):
            raise DestinationBlockedError("Blocked non-public IP at TLS connection time.")

        ctx = ssl.create_default_context(cafile=certifi.where())
        af = socket.AF_INET6 if ":" in target_ip else socket.AF_INET
        with socket.socket(af, socket.SOCK_STREAM) as raw_sock:
            raw_sock.settimeout(5.0)
            raw_sock.connect((target_ip, port))
            with ctx.wrap_socket(raw_sock, server_hostname=host) as tls_sock:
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
            "host": host,
            "connected_ip": target_ip,
            "tls_version": tls_ver,
            "cipher": cipher[0] if cipher else None,
            "subject_cn": subject.get("commonName"),
            "issuer_o": issuer.get("organizationName") or issuer.get("commonName"),
            "not_after": not_after,
            "days_remaining": days_remaining,
            "latency_ms": latency_ms,
            "timestamp": _now_iso(),
            "evidence": f"Valid {tls_ver} certificate for {subject.get('commonName', host)}; expires in {days_remaining} day(s).",
            "limitations": "OCSP/CRL revocation stapling is not checked offline.",
        }
    except (DestinationBlockedError, ssl.SSLError, OSError, ValueError) as exc:
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        return {
            "check": "tls_inspect",
            "mode": "Live",
            "status": "fail",
            "latency_ms": latency_ms,
            "timestamp": _now_iso(),
            "evidence": f"TLS inspection failed: {type(exc).__name__}: {str(exc)[:140]}",
            "limitations": "Connection closed before completing TLS verification.",
        }


def _pinned_request(method, validated):
    normalized, host, _port, ips = validated
    origin = httpx.URL(normalized)
    authority = origin.netloc.decode("ascii")
    timeout = httpx.Timeout(TOTAL_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)
    # Separate connection pools prevent reuse across TLS identities sharing one IP.
    with (
        httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False, cookies=None) as client,
        client.stream(method, origin.copy_with(host=ips[0]), headers={
            "Host": authority, "Accept-Encoding": "identity", "User-Agent": USER_AGENT
        }, extensions={"sni_hostname": host}) as response,
    ):
        if response.headers.get("content-encoding", "identity").lower() != "identity":
            raise DestinationBlockedError("Encoded diagnostic response is unsupported.")
        data = bytearray()
        for chunk in response.iter_raw(chunk_size=8192):
            if len(data) < MAX_BODY_BYTES:
                data.extend(chunk[:MAX_BODY_BYTES - len(data)])
            if len(data) >= MAX_BODY_BYTES:
                break
        return httpx.Response(response.status_code, headers=response.headers, content=bytes(data))


def run_http_probe(url: str) -> dict[str, Any]:
    """Execute bounded SSRF-proof HTTP/HTTPS probe with per-hop redirect validation and no proxies."""
    started = time.perf_counter()
    redirects: list[dict[str, Any]] = []
    current_url = url
    try:
        for hop in range(MAX_REDIRECT_HOPS + 1):
            validated = validate_public_url(current_url)
            normalized, host, _, ips = validated
            resp = _pinned_request("GET", validated)
            body_bytes = resp.content
            safe_headers = {k: resp.headers.get(k) for k in SAFE_HEADER_ALLOWLIST if resp.headers.get(k)}

            if 300 <= resp.status_code < 400 and resp.headers.get("location"):
                loc = urljoin(normalized, resp.headers["location"])
                redirects.append({"hop": hop + 1, "from": normalized, "status": resp.status_code, "to": loc})
                if hop >= MAX_REDIRECT_HOPS:
                    raise DestinationBlockedError("Maximum redirect count exceeded.")
                current_url = loc
                continue

            latency_ms = max(1, int((time.perf_counter() - started) * 1000))
            status_label, cat = classify_http_outcome(resp.status_code, resp.headers, body_bytes)
            outcome_state = classify_outcome_state(resp.status_code, resp.headers, body_bytes)
            return {
                "check": "http_probe",
                "mode": "Live",
                "status": status_label,
                "outcome_state": outcome_state,
                "category": cat,
                "url": normalized,
                "host": host,
                "resolved_ip": ips[0],
                "status_code": resp.status_code,
                "latency_ms": latency_ms,
                "bytes_read": min(len(body_bytes), MAX_STREAM_BYTES),
                "headers": safe_headers,
                "redirects": redirects,
                "timestamp": _now_iso(),
                "evidence": f"HTTP {resp.status_code} ({cat}) from {host} ({ips[0]}) in {latency_ms}ms.",
                "limitations": "Stream capped at 1MB and discarded; no cookies, no JS, fixed User-Agent.",
            }
    except DestinationBlockedError as exc:
        return {
            "check": "http_probe",
            "mode": "Live",
            "status": "blocked",
            "category": "Destination Blocked",
            "latency_ms": max(1, int((time.perf_counter() - started) * 1000)),
            "redirects": redirects,
            "timestamp": _now_iso(),
            "evidence": str(exc),
            "limitations": "Target or redirect destination rejected by SSRF policy.",
        }
    except httpx.TimeoutException:
        return {
            "check": "http_probe",
            "mode": "Live",
            "status": "fail",
            "outcome_state": "timed_out",
            "category": "Connection Timeout",
            "latency_ms": max(1, int((time.perf_counter() - started) * 1000)),
            "redirects": redirects,
            "timestamp": _now_iso(),
            "evidence": "HTTP request timed out after 5s.",
            "limitations": "Remote host did not respond within timeout budget.",
        }
    except httpx.HTTPError as exc:
        return {
            "check": "http_probe",
            "mode": "Live",
            "status": "fail",
            "outcome_state": "unavailable",
            "category": "Connection Error",
            "latency_ms": max(1, int((time.perf_counter() - started) * 1000)),
            "redirects": redirects,
            "timestamp": _now_iso(),
            "evidence": f"HTTP connection failed: {type(exc).__name__}",
            "limitations": "Network or remote endpoint refused connection.",
        }


def run_private_lab_probe(db: Session, service_key: str) -> dict[str, Any]:
    """Probe an explicitly seeded disposable loopback target by fixed service_key."""
    settings = get_settings()
    if not settings.MONITORING_ENABLED or settings.is_production:
        raise DestinationBlockedError("Private lab diagnostics are disabled in this environment.")
    svc = db.query(MonitoredService).filter(MonitoredService.service_key == service_key).first()
    if not svc:
        raise DestinationBlockedError(f"Unknown private lab service '{service_key}'.")

    from app.services.enterprise_seed import MONITORED_LAB_TARGETS
    if (service_key, svc.target_url, svc.health_path) not in {(k, u, h) for k, _, u, h, _ in MONITORED_LAB_TARGETS}:
        raise DestinationBlockedError("Service does not match a seeded diagnostic target.")
    parsed = urlparse(svc.target_url)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or parsed.port not in ALLOWED_LAB_PORTS:
        raise DestinationBlockedError("Private lab target failed loopback port allowlist.")

    probe_url = f"http://127.0.0.1:{parsed.port}{svc.health_path}"
    started = time.perf_counter()
    try:
        with httpx.Client(timeout=2.0, follow_redirects=False, trust_env=False) as client:
            with client.stream("GET", probe_url) as resp:
                code = resp.status_code
            latency_ms = max(1, int((time.perf_counter() - started) * 1000))
            is_up = 200 <= code < 300
            return {
                "check": "private_lab_probe",
                "mode": "Simulated Private Lab",
                "service_key": svc.service_key,
                "service_name": svc.name,
                "status": "pass" if is_up else "fail",
                "status_code": resp.status_code,
                "latency_ms": latency_ms,
                "timestamp": _now_iso(),
                "evidence": f"{svc.name} returned HTTP {resp.status_code} in {latency_ms}ms.",
                "limitations": "Disposable local lab target only; never scans host or external services.",
            }
    except httpx.HTTPError as exc:
        return {
            "check": "private_lab_probe",
            "mode": "Simulated Private Lab",
            "service_key": svc.service_key,
            "service_name": svc.name,
            "status": "fail",
            "status_code": None,
            "latency_ms": max(1, int((time.perf_counter() - started) * 1000)),
            "timestamp": _now_iso(),
            "evidence": f"{svc.name} unreachable on loopback port {parsed.port} ({type(exc).__name__}).",
            "limitations": "Disposable local lab target may be stopped or simulating an outage.",
        }


def run_api_studio_check(
    url: str,
    method: str = "GET",
    expected_status: int = 200,
    expected_keys: list[str] | None = None,
    tier: DestinationTier = DestinationTier.authorized,
) -> dict[str, Any]:
    """Execute read-only GET/HEAD API validation with SSRF, tier gating, content-type, and JSON schema checks."""
    if tier != DestinationTier.authorized:
        raise DestinationBlockedError("API Testing Studio is blocked below authorized tier.")
    clean_method = method.upper().strip()
    if clean_method not in ("GET", "HEAD"):
        raise DestinationBlockedError("API Testing Studio permits read-only GET and HEAD requests only.")

    started = time.perf_counter()
    validated = validate_public_url(url)
    normalized, host, _, ips = validated
    try:
        resp = _pinned_request(clean_method, validated)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        ctype = resp.headers.get("content-type", "")
        is_json = "json" in ctype.lower()
        schema_keys: list[str] = []
        missing_keys: list[str] = []
        json_valid = False
        if clean_method == "GET" and resp.content:
            raw_body = resp.content[:MAX_BODY_BYTES]
            try:
                parsed = json.loads(raw_body)
                json_valid = True
                if isinstance(parsed, dict):
                    schema_keys = sorted(str(k) for k in parsed)[:20]
                    for req_k in expected_keys or []:
                        if req_k.strip() and req_k.strip() not in parsed:
                            missing_keys.append(req_k.strip())
                elif isinstance(parsed, list):
                    schema_keys = [f"array[{len(parsed)}]"]
            except ValueError:
                json_valid = False

        status_ok = resp.status_code == expected_status
        passed = status_ok and (not expected_keys or (json_valid and isinstance(parsed, dict) and not missing_keys))
        return {
            "check": "api_studio",
            "mode": "Live Read-Only API",
            "method": clean_method,
            "url": normalized,
            "host": host,
            "resolved_ip": ips[0],
            "status": "pass" if passed else "fail",
            "status_code": resp.status_code,
            "expected_status": expected_status,
            "content_type": ctype,
            "is_json": is_json or json_valid,
            "json_valid": json_valid,
            "schema_keys": schema_keys,
            "missing_keys": missing_keys,
            "latency_ms": latency_ms,
            "timestamp": _now_iso(),
            "evidence": f"{clean_method} {normalized} -> HTTP {resp.status_code} ({ctype or 'no content-type'}) in {latency_ms}ms.",
            "limitations": "Read-only GET/HEAD only; no custom auth headers or write operations.",
        }
    except httpx.TimeoutException:
        return {
            "check": "api_studio",
            "mode": "Live Read-Only API",
            "status": "fail",
            "latency_ms": max(1, int((time.perf_counter() - started) * 1000)),
            "timestamp": _now_iso(),
            "evidence": "API request timed out after 5s.",
            "limitations": "Read-only GET/HEAD only.",
        }
    except httpx.HTTPError as exc:
        return {
            "check": "api_studio",
            "mode": "Live Read-Only API",
            "status": "fail",
            "latency_ms": max(1, int((time.perf_counter() - started) * 1000)),
            "timestamp": _now_iso(),
            "evidence": f"API request failed: {type(exc).__name__}",
            "limitations": "Read-only GET/HEAD only.",
        }


def run_browser_diagnostics(
    url: str,
    tier: DestinationTier = DestinationTier.authorized,
) -> dict[str, Any]:
    """Run isolated page/asset/same-origin link diagnostics; requires authorized tier."""
    if tier != DestinationTier.authorized:
        raise DestinationBlockedError("Browser diagnostics are blocked below authorized tier.")
    validated = validate_public_url(url)
    normalized, _host, _, ips = validated
    has_playwright = importlib.util.find_spec("playwright") is not None
    started = time.perf_counter()

    broken_links: list[dict[str, Any]] = []
    checked_links: list[dict[str, Any]] = []
    asset_refs: list[str] = []
    page_status: int | None = None

    try:
        resp = _pinned_request("GET", validated)
        page_status = resp.status_code
        html = resp.text[:MAX_BODY_BYTES]
        asset_refs = re.findall(r'(?:src|href)=["\']([^"\']+)["\']', html, flags=re.IGNORECASE)[:20]

        same_origin_urls: list[str] = []
        for ref in asset_refs:
            abs_url = urljoin(normalized, ref)
            p = urlparse(abs_url)
            if p.scheme == urlparse(normalized).scheme and p.netloc.lower() == urlparse(normalized).netloc.lower() and abs_url not in same_origin_urls:
                same_origin_urls.append(abs_url)
            if len(same_origin_urls) >= 5:
                break

        for link in same_origin_urls:
            try:
                lr = _pinned_request("HEAD", validate_public_url(link))
                entry = {"url": link, "status_code": lr.status_code, "ok": 200 <= lr.status_code < 300}
                checked_links.append(entry)
                if not entry["ok"]:
                    broken_links.append(entry)
            except (DestinationBlockedError, httpx.HTTPError) as exc:
                entry = {"url": link, "status_code": None, "ok": False, "detail": type(exc).__name__}
                checked_links.append(entry)
                broken_links.append(entry)
    except httpx.HTTPError as exc:
        return {
            "check": "browser_diagnostics",
            "playwright_available": has_playwright,
            "headless_browser_executed": False,
            "status": "fail",
            "url": normalized,
            "latency_ms": max(1, int((time.perf_counter() - started) * 1000)),
            "evidence": f"Page fetch failed: {type(exc).__name__}",
            "limitations": "Playwright is not installed in .venv; headless JS console capture unavailable.",
        }

    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    return {
        "check": "browser_diagnostics",
        "playwright_available": has_playwright,
        "headless_browser_executed": False,
        "status": "pass" if (page_status and 200 <= page_status < 300 and not broken_links) else "fail",
        "url": normalized,
        "resolved_ip": ips[0],
        "page_status_code": page_status,
        "page_load_ms": latency_ms,
        "resource_references_found": len(asset_refs),
        "same_origin_links_checked": checked_links,
        "broken_links": broken_links,
        "timestamp": _now_iso(),
        "evidence": f"Page HTTP {page_status} loaded in {latency_ms}ms; {len(asset_refs)} asset/link refs parsed, {len(broken_links)} broken same-origin link(s).",
        "limitations": "Playwright is not installed in .venv; JS console error execution is disabled (safe HTTP & same-origin link validation performed).",
    }


def run_redirect_trace(url: str, tier: DestinationTier = DestinationTier.guest_passive) -> dict[str, Any]:
    """Trace validated redirects using the isolated probe runner."""
    return run_isolated_probe(tool_name="redirect_trace", url=url, validator=validate_public_url, tier=tier)


def run_header_audit(url: str, tier: DestinationTier = DestinationTier.guest_passive) -> dict[str, Any]:
    """Audit whitelisted response headers using the isolated probe runner."""
    return run_isolated_probe(tool_name="header_audit", url=url, validator=validate_public_url, tier=tier)


_OWNERSHIP_CHALLENGES: dict[tuple[str, str], tuple[str, float]] = {}
_AUTHORIZED_OWNERSHIPS: dict[tuple[str, str], float] = {}


def verify_captcha_hook(captcha_token: str | None = None) -> bool:
    """Turnstile/CAPTCHA hook for guest_challenged tier (disabled locally by default)."""
    settings = get_settings()
    if not settings.DIAGNOSTICS_CAPTCHA_ENABLED:
        return True
    if not settings.TURNSTILE_ENABLED or not captcha_token or len(captcha_token.strip()) < 16:
        return False
    from app.services.turnstile_service import (
        TurnstileVerificationError,
        verify_turnstile_token,
    )

    try:
        verify_turnstile_token(captcha_token, expected_action="diagnostics_challenged")
        return True
    except TurnstileVerificationError:
        return False


def has_domain_ownership(actor_key: str, host: str) -> bool:
    """Return True if actor holds a non-expired domain ownership grant for host."""
    exp = _AUTHORIZED_OWNERSHIPS.get((actor_key, host.lower().rstrip(".")), 0.0)
    return exp > time.monotonic()


def resolve_effective_tier(
    requested_tier: DestinationTier,
    *,
    actor_key: str,
    host: str,
    is_admin: bool = False,
    captcha_token: str | None = None,
) -> DestinationTier:
    """Enforce backend tier gating: guest_passive -> guest_challenged (CAPTCHA) -> authorized (ownership/admin)."""
    tier = DestinationTier(requested_tier)
    if tier == DestinationTier.guest_passive:
        return DestinationTier.guest_passive
    if tier == DestinationTier.guest_challenged:
        if not verify_captcha_hook(captcha_token):
            raise DestinationBlockedError("CAPTCHA verification required for guest_challenged tier.")
        return DestinationTier.guest_challenged
    if is_admin or has_domain_ownership(actor_key, host):
        return DestinationTier.authorized
    raise DestinationBlockedError("Authorized tier requires domain-ownership proof or an admin session.")


def create_ownership_challenge(actor_key: str, url: str) -> dict[str, Any]:
    """Issue a time-limited (15m) domain-ownership verification token for a public domain."""
    _, host, _, _ = validate_public_url(url)
    token = f"resolvanta-verify-{secrets.token_hex(12)}"
    expires_at = time.monotonic() + 900
    _OWNERSHIP_CHALLENGES[(actor_key, host)] = (token, expires_at)
    return {
        "host": host,
        "token": token,
        "expires_in_seconds": 900,
        "dns_txt_record": f"_resolvanta-verify.{host}",
        "dns_txt_value": f"resolvanta-verify={token}",
        "well_known_url": f"https://{host}/.well-known/resolvanta-verify.txt",
    }


def verify_ownership_challenge(
    actor_key: str,
    url: str,
    *,
    method: str = "well_known",
    txt_lookup: Any = None,
) -> dict[str, Any]:
    """Verify domain ownership via DNS TXT or /.well-known/resolvanta-verify.txt using Phase 1 SSRF validation."""
    _, host, _, _ = validate_public_url(url)
    entry = _OWNERSHIP_CHALLENGES.get((actor_key, host))
    if not entry or entry[1] <= time.monotonic():
        raise DestinationBlockedError("No active domain-ownership challenge found; request a fresh token.")
    expected_token = entry[0]

    verified = False
    if method == "dns_txt":
        name = f"_resolvanta-verify.{host}"
        if txt_lookup is None:
            import dns.exception
            import dns.resolver

            try:
                answers = dns.resolver.resolve(name, "TXT", lifetime=3, search=False)
                records = [b"".join(rr.strings).decode("ascii", errors="replace") for rr in answers]
            except dns.exception.DNSException:
                records = []
        else:
            records = txt_lookup(name)
        verified = f"resolvanta-verify={expected_token}" in records
    elif method == "well_known":
        well_known = f"https://{host}/.well-known/resolvanta-verify.txt"
        validated = validate_public_url(well_known)
        try:
            resp = _pinned_request("GET", validated)
        except httpx.HTTPError as exc:
            raise DestinationBlockedError("Ownership endpoint unavailable.") from exc
        verified = resp.status_code == 200 and resp.text.strip() == expected_token
    else:
        raise DestinationBlockedError("Ownership verification method must be 'well_known' or 'dns_txt'.")

    if not verified:
        raise DestinationBlockedError("Domain-ownership proof could not be verified.")

    _OWNERSHIP_CHALLENGES.pop((actor_key, host), None)
    _AUTHORIZED_OWNERSHIPS[(actor_key, host)] = time.monotonic() + 3600
    return {"verified": True, "host": host, "tier": DestinationTier.authorized.value, "expires_in_seconds": 3600}


def purge_expired_diagnostic_runs(db: Session, max_age_hours: int = 24) -> int:
    """Purge DiagnosticRun records older than max_age_hours (default 24h)."""
    cutoff = datetime.now(UTC) - timedelta(hours=max(1, max_age_hours))
    deleted = db.query(DiagnosticRun).filter(DiagnosticRun.created_at < cutoff).delete(synchronize_session=False)
    return int(deleted or 0)
