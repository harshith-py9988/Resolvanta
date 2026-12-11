"""Technical Support Skill Assessment & Interview Practice Mode (deterministic scoring)."""

import re

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import get_settings


def _require_private_lab_enabled() -> None:
    if not get_settings().PRIVATE_LAB_PUBLIC_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Private assessment exercises are not exposed on the public website.",
        )


router = APIRouter(
    prefix="/api/assessment",
    tags=["Skill Assessment & Interview Practice"],
    dependencies=[Depends(_require_private_lab_enabled)],
)

CHALLENGES = [
    {
        "id": "assess-dns-wifi",
        "title": "Wi-Fi Connected, Websites Fail (DNS Isolation)",
        "difficulty": "Beginner",
        "domain": "Networking / DNS",
        "prompt": "A user on WORKSTATION-042 is connected to Wi-Fi, can ping 198.51.100.8, but browser loads fail with NXDOMAIN.",
        "progressive_hints": [
            "Hint 1: Check assigned IPv4 and DNS servers before resetting adapters.",
            "Hint 2: Compare direct IP ping vs hostname nslookup.",
        ],
        "available_commands": [
            "ipconfig /all",
            "ping 198.51.100.8",
            "nslookup app.example.com",
            "ipconfig /flushdns",
            "format C:",
        ],
        "expected_commands": ["ipconfig /all", "ping 198.51.100.8", "nslookup app.example.com"],
        "expected_sequence_prefix": ["ipconfig /all", "ping 198.51.100.8"],
        "root_cause_keywords": ["dns", "198.51.100.50", "unreachable", "static", "resolver"],
        "resolution_keywords": ["dhcp", "flushdns", "dns", "automatic"],
        "verification_keywords": ["nslookup", "browser", "website", "loads", "resolves"],
        "expected_escalation": "L1",
        "post_explanation": "Layer 3 IP connectivity worked (ping succeeded), isolating the fault to an unreachable static DNS server. Switching to DHCP DNS and flushing cache resolves it at L1.",
    },
    {
        "id": "assess-dhcp-apipa",
        "title": "169.254.x.x APIPA Address on Ethernet",
        "difficulty": "Beginner",
        "domain": "Networking / DHCP",
        "prompt": "A workstation shows No Internet and ipconfig reports Autoconfiguration IPv4 Address 169.254.44.18.",
        "progressive_hints": [
            "Hint 1: 169.254.x.x means DHCP discovery failed.",
            "Hint 2: Release and renew the lease after checking switch VLAN/scope.",
        ],
        "available_commands": [
            "ipconfig /all",
            "ipconfig /release",
            "ipconfig /renew",
            "ping 192.0.2.1",
            "del /f *.log",
        ],
        "expected_commands": ["ipconfig /all", "ipconfig /release", "ipconfig /renew"],
        "expected_sequence_prefix": ["ipconfig /all", "ipconfig /release"],
        "root_cause_keywords": ["dhcp", "apipa", "lease", "scope", "exhausted"],
        "resolution_keywords": ["renew", "dhcp", "scope", "vlan", "reclaim"],
        "verification_keywords": ["ip", "gateway", "ping", "valid"],
        "expected_escalation": "L2",
        "post_explanation": "APIPA indicates DHCP failure. Client release/renew confirms the issue, while expanding or reclaiming an exhausted VLAN DHCP scope requires L2 network support.",
    },
    {
        "id": "assess-linux-nginx",
        "title": "Linux Web Service Failed After Config Edit",
        "difficulty": "Advanced",
        "domain": "Linux / Services / API",
        "prompt": "Internal portal returns 502 Bad Gateway. systemctl status nginx shows failed (exit-code 1).",
        "progressive_hints": [
            "Hint 1: Validate nginx syntax before restarting the daemon.",
            "Hint 2: Inspect journalctl -u nginx for the failing config line.",
        ],
        "available_commands": [
            "systemctl status nginx --no-pager",
            "nginx -t",
            "journalctl -u nginx -n 30",
            "systemctl restart nginx",
            "rm -rf /etc/nginx",
        ],
        "expected_commands": ["systemctl status nginx --no-pager", "nginx -t", "systemctl restart nginx"],
        "expected_sequence_prefix": ["systemctl status nginx --no-pager", "nginx -t"],
        "root_cause_keywords": ["syntax", "typo", "config", "proxy_pass", "nginx"],
        "resolution_keywords": ["fix", "proxy_pass", "nginx -t", "restart"],
        "verification_keywords": ["active", "200", "curl", "status"],
        "expected_escalation": "L3",
        "post_explanation": "Validating syntax with nginx -t pinpoints the bad directive before restarting. Production reverse-proxy config changes belong to L3 systems engineering.",
    },
    {
        "id": "assess-db-slow",
        "title": "Slow Database Query & Connection Failure",
        "difficulty": "Intermediate",
        "domain": "Databases / SQL",
        "prompt": "An inventory query takes 12 seconds under load, and another service reports SQL connection refused on port 3306.",
        "progressive_hints": [
            "Hint 1: Use EXPLAIN to check whether the slow query performs a full table scan.",
            "Hint 2: Check ss -tlnp or bind-address for port 3306 reachability.",
        ],
        "available_commands": [
            "EXPLAIN SELECT * FROM tickets WHERE category='VPN'",
            "ss -tlnp | grep 3306",
            "nc -zv 10.0.20.15 3306",
            "CREATE INDEX ix_cat ON tickets(category)",
            "DROP TABLE tickets",
        ],
        "expected_commands": ["EXPLAIN SELECT * FROM tickets WHERE category='VPN'", "ss -tlnp | grep 3306", "CREATE INDEX ix_cat ON tickets(category)"],
        "expected_sequence_prefix": ["EXPLAIN SELECT * FROM tickets WHERE category='VPN'"],
        "root_cause_keywords": ["index", "scan", "bind", "127.0.0.1", "3306"],
        "resolution_keywords": ["index", "bind", "firewall", "3306"],
        "verification_keywords": ["explain", "ms", "nc", "succeeds"],
        "expected_escalation": "L2",
        "post_explanation": "EXPLAIN reveals full table scans fixed by indexing, while ss -tlnp exposes 127.0.0.1-only binding blocking remote app servers.",
    },
]


class AssessmentSubmit(BaseModel):
    challenge_id: str
    selected_commands: list[str] = Field(..., min_length=1, max_length=10)
    root_cause: str = Field(..., min_length=5, max_length=1000)
    resolution: str = Field(..., min_length=5, max_length=1000)
    verification: str = Field(..., min_length=5, max_length=1000)
    escalation_tier: str = Field(default="L1")


@router.get("/challenges")
def list_challenges():
    return [
        {
            "id": c["id"],
            "title": c["title"],
            "difficulty": c["difficulty"],
            "domain": c["domain"],
            "prompt": c["prompt"],
            "progressive_hints": c["progressive_hints"],
            "available_commands": c["available_commands"],
        }
        for c in CHALLENGES
    ]


@router.post("/evaluate")
def evaluate_assessment(payload: AssessmentSubmit):
    challenge = next((c for c in CHALLENGES if c["id"] == payload.challenge_id), None)
    if not challenge:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Challenge not found.")

    if any(cmd not in challenge["available_commands"] for cmd in payload.selected_commands):
        raise HTTPException(status_code=422, detail="Select commands from this challenge.")

    # 1. Diagnostic command selection (20 pts)
    expected_cmds = set(challenge["expected_commands"])
    chosen = set(payload.selected_commands)
    hits = len(expected_cmds.intersection(chosen))
    destructive = any(d in cmd for cmd in payload.selected_commands for d in ("format", "rm -rf", "DROP TABLE", "del /f"))
    cmd_score = 0 if destructive else int((hits / len(expected_cmds)) * 20)

    # 2. Logical troubleshooting sequence (15 pts)
    prefix = challenge["expected_sequence_prefix"]
    seq_ok = len(payload.selected_commands) >= len(prefix) and payload.selected_commands[: len(prefix)] == prefix
    seq_score = 15 if (seq_ok and not destructive) else (8 if hits >= 2 and not destructive else 0)

    # 3. Root cause accuracy (20 pts)
    rc_lower = payload.root_cause.lower()
    rc_hits = sum(1 for k in challenge["root_cause_keywords"] if re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", rc_lower))
    rc_score = 20 if rc_hits >= 2 else (10 if rc_hits == 1 else 0)

    # 4. Resolution effectiveness (20 pts)
    res_lower = payload.resolution.lower()
    res_hits = sum(1 for k in challenge["resolution_keywords"] if re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", res_lower))
    res_score = 20 if res_hits >= 2 else (10 if res_hits == 1 else 0)

    # 5. Verification completeness (10 pts)
    ver_lower = payload.verification.lower()
    ver_hits = sum(1 for k in challenge["verification_keywords"] if re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", ver_lower))
    ver_score = 10 if ver_hits >= 1 else 0

    # 6. Documentation quality (10 pts)
    doc_len = len(payload.root_cause.strip()) + len(payload.resolution.strip()) + len(payload.verification.strip())
    doc_score = 10 if doc_len >= 60 else (5 if doc_len >= 30 else 0)

    # 7. Escalation decision (5 pts)
    esc_score = 5 if payload.escalation_tier == challenge["expected_escalation"] else 0

    total = cmd_score + seq_score + rc_score + res_score + ver_score + doc_score + esc_score
    suggestions: list[str] = []
    if destructive:
        suggestions.append("Avoid destructive commands (format, rm -rf, DROP TABLE) during triage.")
    if cmd_score < 20:
        suggestions.append(f"Include core diagnostic commands: {', '.join(challenge['expected_commands'])}.")
    if seq_score < 15:
        suggestions.append(f"Start diagnostics in logical order: {' -> '.join(prefix)}.")
    if rc_score < 20:
        suggestions.append("State the exact technical root cause clearly.")
    if ver_score < 10:
        suggestions.append("Include a concrete verification check confirming recovery.")
    if esc_score == 0:
        suggestions.append(f"Expected escalation tier for this scenario is {challenge['expected_escalation']}.")

    return {
        "challenge_id": challenge["id"],
        "score": total,
        "max_score": 100,
        "breakdown": {
            "command_selection": cmd_score,
            "troubleshooting_sequence": seq_score,
            "root_cause_accuracy": rc_score,
            "resolution_effectiveness": res_score,
            "verification_completeness": ver_score,
            "documentation_quality": doc_score,
            "escalation_decision": esc_score,
        },
        "suggestions": suggestions,
        "post_explanation": challenge["post_explanation"],
    }
