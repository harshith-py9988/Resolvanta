"""Adaptive Troubleshooting Engine, Incident Intelligence, Log Analyzer, and Predictive Analytics."""

import re
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.models import Incident, KnowledgeBaseArticle
from app.services.ai_service import (
    _sanitize_external_prompt,
    _sanitize_untrusted_text,
    _tfidf_rank,
)

# Deterministic branching decision tree for Adaptive Troubleshooting
DECISION_TREE: dict[str, list[dict[str, Any]]] = {
    "Network Connectivity": [
        {
            "step": 1,
            "requires_evidence": [],
            "command": "ipconfig /all",
            "expected": "Check IPv4 address, Subnet Mask, Default Gateway, and DNS Servers.",
            "hint": "Look for 169.254.x.x (APIPA/DHCP failure) or a missing/unreachable DNS IP.",
            "likely_cause_if_failed": "DHCP lease failure or misconfigured static IP/DNS.",
        },
        {
            "step": 2,
            "requires_evidence": ["ip_valid"],
            "command": "ping 198.51.100.8",
            "expected": "0% packet loss confirms Layer 3 IP connectivity.",
            "hint": "If ping by IP succeeds while websites fail, the issue is DNS resolution.",
            "likely_cause_if_failed": "Default gateway or ISP/WAN link is unreachable.",
        },
        {
            "step": 3,
            "requires_evidence": ["ping_ok"],
            "command": "nslookup app.example.com",
            "expected": "Returns valid A record from configured DNS server.",
            "hint": "Timeout or NXDOMAIN against configured DNS indicates unreachable DNS server or stale cache.",
            "likely_cause_if_failed": "Unreachable DNS server or corrupted local DNS resolver cache.",
        },
    ],
    "VPN & Remote Access": [
        {
            "step": 1,
            "requires_evidence": [],
            "command": "nslookup vpn.example.com",
            "expected": "Resolves VPN gateway hostname to expected public IP.",
            "hint": "Verify base internet and DNS work before testing the VPN tunnel.",
            "likely_cause_if_failed": "DNS failure preventing VPN gateway lookup.",
        },
        {
            "step": 2,
            "requires_evidence": ["dns_ok"],
            "command": "Test-NetConnection vpn.example.com -Port 443",
            "expected": "TcpTestSucceeded: True on fallback TCP 443.",
            "hint": "Restricted/hotel Wi-Fi often blocks UDP 1194; test TCP 443 fallback.",
            "likely_cause_if_failed": "Firewall or captive portal blocking VPN port.",
        },
    ],
    "System Administration": [
        {
            "step": 1,
            "requires_evidence": [],
            "command": "sc query <ServiceName>  # or: systemctl status <service>",
            "expected": "State is RUNNING / active (running).",
            "hint": "Inspect Win32 exit code (e.g., 1069 = logon failure) or systemd exit reason.",
            "likely_cause_if_failed": "Service stopped due to expired credentials or config syntax error.",
        },
        {
            "step": 2,
            "requires_evidence": ["service_stopped"],
            "command": "Get-EventLog -LogName System -Newest 20  # or: journalctl -u <service> -n 30",
            "expected": "Identifies exact startup failure or configuration line.",
            "hint": "Validate config syntax (e.g., nginx -t) or service logon account before restarting.",
            "likely_cause_if_failed": "Configuration syntax error or permission/account lock.",
        },
    ],
}

DEFAULT_STEPS = [
    {
        "step": 1,
        "requires_evidence": [],
        "command": "Check service logs and reproduce the symptom in an isolated test.",
        "expected": "Capture exact error code, timestamp, and scope.",
        "hint": "Separate single-user symptoms from multi-user outages first.",
        "likely_cause_if_failed": "Insufficient diagnostic evidence collected yet.",
    },
    {
        "step": 2,
        "requires_evidence": ["reproduced"],
        "command": "Verify configuration, permissions, and recent changes.",
        "expected": "Identify misconfiguration, missing dependency, or permission block.",
        "hint": "Compare against a known-good working baseline.",
        "likely_cause_if_failed": "Configuration drift or access control mismatch.",
    },
]


def run_adaptive_troubleshoot(
    category: str,
    symptoms: str,
    observed_evidence: list[str],
    current_step: int = 0,
) -> dict[str, Any]:
    """Recommend next diagnostic step, progressive hint, and likely root causes from evidence."""
    steps = DECISION_TREE.get(category, DEFAULT_STEPS)
    ev_set = {e.strip().lower() for e in observed_evidence if e.strip()}

    next_step = steps[0]
    for candidate in steps:
        if not set(candidate["requires_evidence"]).issubset(ev_set):
            break
        next_step = candidate
        if candidate["step"] > current_step:
            break

    likely_causes: list[str] = []
    if "apipa_169" in ev_set:
        likely_causes.append("DHCP lease failure (169.254.x.x APIPA): DHCP server unreachable or scope exhausted.")
    if "ping_ok" in ev_set and "dns_timeout" in ev_set:
        likely_causes.append("DNS resolution failure: Layer 3 IP connectivity works, but DNS server is timing out.")
    if "port_blocked" in ev_set:
        likely_causes.append("Firewall/port block: Required TCP/UDP port is blocked on the network path.")
    if "exit_1069" in ev_set:
        likely_causes.append("Windows Service logon failure (Exit 1069): Service account password expired or invalid.")
    if "http_500" in ev_set:
        likely_causes.append("Unhandled backend application exception (check server error logs).")
    if not likely_causes:
        likely_causes.append("If the diagnostic fails: " + next_step["likely_cause_if_failed"])

    return {
        "is_simulation": True,
        "simulation_notice": "SIMULATED ADAPTIVE GUIDANCE — No real OS commands are executed.",
        "category": category,
        "current_step": next_step["step"],
        "total_steps": len(steps),
        "next_recommended_command": next_step["command"],
        "expected_result": next_step["expected"],
        "progressive_hint": next_step["hint"],
        "likely_root_causes": likely_causes,
        "verification_required": True,
        "verification_checklist": [
            "Confirm original symptom no longer reproduces.",
            "Verify end-to-end connectivity or service health.",
            "Document root cause and verification notes before closing.",
        ],
    }


def suggest_triage(db: Session, title: str, description: str) -> dict[str, Any]:
    """Explainable AI-assisted categorization, Impact/Urgency suggestion, and Priority recommendation."""
    text = _sanitize_untrusted_text(f"{title} {description}").lower()

    cat_rules = [
        ("VPN & Remote Access", "Tunnel", ["vpn", "tunnel", "remote", "1194", "443"]),
        ("Network Connectivity", "DHCP", ["dhcp", "apipa", "169.254", "lease"]),
        ("Network Connectivity", "DNS", ["dns", "nxdomain", "nslookup", "website", "websites", "wi-fi", "wifi", "ping"]),
        ("Identity & Access", "Active Directory", ["login", "password", "locked", "4740", "permission", "access denied", "icacls"]),
        ("Hardware & Peripherals", "Printer", ["printer", "spooler", "print", "offline"]),
        ("Endpoint Performance", "Disk Space", ["disk", "space", "slow", "cpu", "memory", "thrashing"]),
        ("System Administration", "Service", ["service", "systemd", "nginx", "1069", "daemon", "port"]),
        ("Software & Applications", "API / Database", ["500", "404", "json", "sql", "database", "install", "1603"]),
    ]

    category = "Software & Applications"
    subcategory = "General"
    matched_kw: list[str] = []
    for cat, sub, kws in cat_rules:
        hits = [k for k in kws if k in text]
        if len(hits) > len(matched_kw):
            matched_kw = hits
            category = cat
            subcategory = sub

    impact = "High" if any(w in text for w in ("all users", "outage", "department", "organization", "server down")) else "Medium"
    urgency = "High" if any(w in text for w in ("cannot", "blocked", "urgent", "down", "crash", "locked", "timeout")) else "Medium"

    matrix = {
        ("High", "High"): "Critical",
        ("High", "Medium"): "High",
        ("Medium", "High"): "High",
        ("Medium", "Medium"): "Medium",
    }
    priority = matrix.get((impact, urgency), "Medium")

    # Find similar historical incidents (DEMO_SHARED only for privacy safety)
    demo_incidents = db.query(Incident).filter(Incident.guest_session_id == "DEMO_SHARED").order_by(Incident.id).all()
    corpus = [(i, f"{i.title} {i.category} {i.root_cause} {i.resolution_summary}") for i in demo_incidents]
    sim_hits = _tfidf_rank(text, corpus, top_k=3)

    reasons = [
        f"Category '{category} / {subcategory}' matched keywords: {', '.join(matched_kw) or 'general symptoms'}.",
        f"Impact={impact}, Urgency={urgency} -> Priority Matrix suggests '{priority}'.",
    ]
    if sim_hits:
        reasons.append(f"Found {len(sim_hits)} similar historical incident(s) via TF-IDF similarity.")

    return {
        "suggested_category": category,
        "suggested_subcategory": subcategory,
        "suggested_impact": impact,
        "suggested_urgency": urgency,
        "suggested_priority": priority,
        "reasons": reasons,
        "similar_incidents": [
            {
                "ticket_number": i.ticket_number,
                "title": i.title,
                "similarity": score,
                "root_cause": i.root_cause,
                "resolution_summary": i.resolution_summary,
            }
            for i, score in sim_hits
        ],
        "requires_confirmation": True,
    }


def review_resolution_quality(
    troubleshooting_notes: str,
    root_cause: str,
    resolution_summary: str,
    verification_notes: str,
) -> dict[str, Any]:
    """Evaluate resolution documentation completeness before incident closure."""
    def documented(text: str, minimum: int) -> bool:
        words = set(re.findall(r"[a-z0-9]+", text.lower()))
        return len(text.strip()) >= minimum and len(words) >= 2

    checks = {
        "troubleshooting_notes_present": documented(troubleshooting_notes, 15),
        "root_cause_clear": documented(root_cause, 12),
        "resolution_actionable": documented(resolution_summary, 15),
        "verification_documented": documented(verification_notes, 8),
    }
    passed = sum(1 for v in checks.values() if v)
    score = int((passed / len(checks)) * 100)
    suggestions = []
    if not checks["troubleshooting_notes_present"]:
        suggestions.append("Add specific diagnostic commands or observations in Troubleshooting Notes.")
    if not checks["root_cause_clear"]:
        suggestions.append("Explain the underlying technical root cause clearly.")
    if not checks["resolution_actionable"]:
        suggestions.append("Document the exact remediation steps taken.")
    if not checks["verification_documented"]:
        suggestions.append("Record verification steps confirming the issue is resolved.")

    return {
        "quality_score": score,
        "scope": "Documentation completeness; technical resolution requires an observed verification result.",
        "checks": checks,
        "ready_for_closure": passed == len(checks),
        "suggestions": suggestions,
    }


def analyze_log_text(raw_log: str) -> dict[str, Any]:
    """Analyze pasted technical logs safely as untrusted input with sensitive data redaction."""
    sanitized = _sanitize_external_prompt(raw_log)
    lower = sanitized.lower()

    patterns = [
        (
            "DNS Resolution Failure",
            ["nxdomain", "dns", "name or service not known", "could not resolve"],
            ["Configured DNS server is unreachable or misconfigured.", "Stale local DNS resolver cache."],
            ["ipconfig /all (or resolvectl status)", "ping 198.51.100.8 (test Layer 3)", "nslookup example.com"],
            ["Switch DNS to automatic DHCP or reachable resolver.", "Run ipconfig /flushdns."],
        ),
        (
            "Database Connection Error",
            ["operationalerror", "can't connect to mysql", "3306", "sqlite", "mysql connection refused", "postgresql connection refused"],
            ["Database service is stopped or bound to 127.0.0.1 only.", "Incorrect host, port, or database path in config."],
            ["Verify DB service status", "Test TCP port 3306 reachability", "Inspect DB connection string path (without exposing secrets)"],
            ["Start DB service or fix bind-address/path configuration."],
        ),
        (
            "HTTP 500 / Application Exception",
            ["500", "internal server error", "traceback", "keyerror", "modulenotfounderror", "attributeerror"],
            ["Unhandled exception in backend route handler.", "Missing Python dependency or bad dictionary key access."],
            ["Inspect application error log around the failing timestamp", "Verify virtual environment dependencies"],
            ["Add defensive key/null checks and verify requirements.txt."],
        ),
        (
            "HTTP 4xx / API or JSON Error",
            ["404", "400", "403", "jsondecodeerror", "malformed json", "not found"],
            ["Incorrect API version or route path.", "Invalid JSON syntax or missing CSRF/auth header."],
            ["Verify exact endpoint URL and HTTP method", "Validate JSON payload syntax"],
            ["Use the documented API route and valid double-quoted JSON."],
        ),
        (
            "Service Failure",
            ["1069", "systemd", "failed", "exit-code", "stopped", "spooler"],
            ["Expired service account logon credentials (1069).", "Configuration syntax error preventing daemon startup."],
            ["sc query <service> or systemctl status <service>", "Validate service config syntax (e.g., nginx -t)"],
            ["Fix config syntax or update service account credentials, then restart service."],
        ),
    ]

    for err_type, kws, causes, diag, sols in patterns:
        if any(k in lower for k in kws):
            return {
                "error_type": err_type,
                "likely_causes": causes,
                "diagnostic_steps": diag,
                "possible_solutions": sols,
                "sanitized_preview": "Recognized log signature: " + err_type,
                "provider": "local_log_analyzer",
            }

    return {
        "error_type": "General Technical Log",
        "likely_causes": ["No specific known signature matched; review timestamp, error code, and service name."],
        "diagnostic_steps": ["Isolate the first ERROR/CRITICAL line in the log.", "Correlate with recent config or network changes."],
        "possible_solutions": ["Search the Knowledge Base for the exact error code or service name."],
        "sanitized_preview": "No recognized diagnostic signature.",
        "provider": "local_log_analyzer",
    }


def compute_predictive_analytics(db: Session, incidents: list[Incident]) -> dict[str, Any]:
    """Transparent statistical & rule-based predictive analytics (clearly labeled as estimates)."""
    now = datetime.now(UTC)
    active = [i for i in incidents if i.status not in ("Resolved", "Closed", "Waiting for user")]

    # Category MTTR baseline
    cat_hours: dict[str, list[float]] = {}
    for i in incidents:
        if i.resolved_at and i.created_at:
            r_dt = i.resolved_at.replace(tzinfo=UTC) if i.resolved_at.tzinfo is None else i.resolved_at
            c_dt = i.created_at.replace(tzinfo=UTC) if i.created_at.tzinfo is None else i.created_at
            cat_hours.setdefault(i.category, []).append(max(0.1, (r_dt - c_dt).total_seconds() / 3600.0))

    breach_risks: list[dict[str, Any]] = []
    for inc in active:
        if not inc.due_at:
            continue
        due = inc.due_at.replace(tzinfo=UTC) if inc.due_at.tzinfo is None else inc.due_at
        remaining_h = (due - now).total_seconds() / 3600.0
        avg_cat_mttr = sum(cat_hours.get(inc.category, [4.0])) / max(len(cat_hours.get(inc.category, [4.0])), 1)
        if remaining_h <= 0:
            risk = "High (Already Breached)"
        elif remaining_h < avg_cat_mttr:
            risk = "High"
        elif remaining_h < avg_cat_mttr * 1.5:
            risk = "Medium"
        else:
            risk = "Low"
        breach_risks.append({
            "ticket_number": inc.ticket_number,
            "title": inc.title,
            "category": inc.category,
            "remaining_hours": round(remaining_h, 2),
            "estimated_cat_mttr": round(avg_cat_mttr, 2),
            "risk_level": risk,
        })

    # Recurring categories & common root causes
    cat_counts = Counter(i.category for i in incidents)
    rc_counts = Counter(i.root_cause.strip() for i in incidents if i.root_cause and i.root_cause.strip())

    # KB Coverage Gaps: categories with incidents but 0 matching published KB articles
    kb_cats = {a.category.strip().casefold() for a in db.query(KnowledgeBaseArticle).filter(KnowledgeBaseArticle.is_published.is_(True)).all()}
    kb_gaps = [
        {"category": cat, "incident_count": cnt, "kb_articles": 0}
        for cat, cnt in cat_counts.most_common()
        if cat.strip().casefold() not in kb_cats
    ]

    # Resolution efficiency: L1 resolved without escalation
    resolved = [i for i in incidents if i.status in ("Resolved", "Closed")]
    l1_resolved = sum(1 for i in resolved if i.escalation_level == "L1")
    l1_efficiency_pct = round((l1_resolved / len(resolved)) * 100, 1) if resolved else 0.0

    return {
        "is_estimate": True,
        "methodology_note": (
            "Statistical Estimates Only: SLA breach risk compares remaining SLA hours against historical "
            "category MTTR. Estimates are not guaranteed outcomes."
        ),
        "sla_breach_risks": sorted(breach_risks, key=lambda r: (r["remaining_hours"] > 0, r["remaining_hours"] - r["estimated_cat_mttr"], r["ticket_number"]))[:25],
        "frequently_affected_categories": [{"category": k, "count": v} for k, v in cat_counts.most_common(5)],
        "common_root_causes": [{"root_cause": k, "count": v} for k, v in rc_counts.most_common(5)],
        "l1_resolution_efficiency_pct": l1_efficiency_pct,
        "kb_coverage_gaps": kb_gaps,
    }
