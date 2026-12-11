"""Idempotent seed data for fictional IT Assets, Monitored Lab Services, Problems, Changes, and Runbooks."""

from sqlalchemy.orm import Session

from app.models.models import (
    Asset,
    ChangeRequest,
    MonitoredService,
    Problem,
    ServiceDependency,
)

FICTIONAL_ASSETS = [
    ("AST-001", "WS-FIN-042", "Laptop", "Windows 11 Enterprise", "Operational", "Finance"),
    ("AST-002", "APP-SRV-01", "Server", "Ubuntu 24.04 LTS", "Operational", "IT Operations"),
    ("AST-003", "DB-SRV-01", "Server", "Ubuntu 24.04 LTS", "Operational", "IT Operations"),
    ("AST-004", "CORE-RTR-01", "Network Device", "RouterOS / IOS", "Operational", "Network Ops"),
    ("AST-005", "VPN-GW-01", "Network Device", "Hardened Linux", "Operational", "Network Ops"),
    ("AST-006", "PRT-FL2-01", "Printer", "Embedded Firmware", "Degraded", "Facilities"),
    ("AST-007", "LAB-API-02", "Software Application", "Python FastAPI", "Operational", "Private Lab"),
    ("AST-008", "LAB-REPORT-06", "Software Application", "Python HTTP", "Operational", "Private Lab"),
]

# Strictly fixed loopback targets inside the private lab (8102-8113) — SSRF-proof allowlist
MONITORED_LAB_TARGETS = [
    ("lab-api-8102", "Lab Ticket API (SCEN-02)", "http://127.0.0.1:8102", "/api/v2/tickets", "AST-007"),
    ("lab-srv-8103", "Lab Unavailable Server (SCEN-03)", "http://127.0.0.1:8103", "/health", "AST-002"),
    ("lab-http-8106", "Lab Reports Service (SCEN-06)", "http://127.0.0.1:8106", "/health", "AST-008"),
    ("lab-err-8107", "Lab Crash Service (SCEN-07)", "http://127.0.0.1:8107", "/health", "AST-002"),
    ("lab-json-8108", "Lab JSON Receiver (SCEN-08)", "http://127.0.0.1:8108", "/health", "AST-007"),
    ("lab-port-8113", "Lab Port Conflict Target (SCEN-13)", "http://127.0.0.1:8113", "/", "AST-004"),
]

RUNBOOKS = [
    {
        "id": "rb-dns-dhcp",
        "title": "DNS & DHCP Connectivity Runbook",
        "category": "Network Connectivity",
        "symptoms": "Wi-Fi/Ethernet connected, browser shows NXDOMAIN or 169.254.x.x APIPA.",
        "prerequisites": "Local network adapter enabled; simulated or PowerShell diagnostic terminal.",
        "steps": [
            "Run ipconfig /all to inspect IPv4, gateway, and DNS server.",
            "If 169.254.x.x -> run ipconfig /release && ipconfig /renew (DHCP branch).",
            "If valid IP -> ping 198.51.100.8 (Layer 3 branch), then nslookup app.example.com.",
        ],
        "expected_outputs": "ping returns 0% loss; nslookup returns valid A record.",
        "escalation_criteria": "Escalate to L2 Network Ops if DHCP scope is exhausted or DNS forwarder is down.",
        "resolution": "Switch DNS to DHCP / reachable resolver and run ipconfig /flushdns.",
        "verification": "nslookup resolves domain and browser loads test page.",
    },
    {
        "id": "rb-api-http",
        "title": "API & HTTP 4xx/5xx Failures Runbook",
        "category": "Software & Applications",
        "symptoms": "HTTP 400 Malformed JSON, 404 Not Found, or 500 Internal Server Error.",
        "prerequisites": "Target loopback URL and server error log path.",
        "steps": [
            "Check exact HTTP status code and response JSON.",
            "For 404 -> verify API version/route (/api/v2/... vs /api/v1/...).",
            "For 500 -> inspect backend error log for unhandled exceptions.",
        ],
        "expected_outputs": "HTTP 200 OK JSON response with expected schema.",
        "escalation_criteria": "Escalate to L3 Engineering if code fix is required for unhandled exception.",
        "resolution": "Fix endpoint URL, validate JSON payload, or patch missing dictionary key guard.",
        "verification": "Repeat HTTP request and confirm HTTP 200.",
    },
    {
        "id": "rb-db-conn",
        "title": "Database Connectivity & Slow Query Runbook",
        "category": "Software & Applications",
        "symptoms": "OperationalError, connection refused on 3306, or slow query latency.",
        "prerequisites": "DB host/port/config path (never expose credentials).",
        "steps": [
            "Verify DB service is listening on expected loopback/private IP.",
            "Run EXPLAIN / EXPLAIN QUERY PLAN on slow queries to detect full table scans.",
        ],
        "expected_outputs": "EXPLAIN uses index (SEARCH) instead of full table SCAN.",
        "escalation_criteria": "Escalate to L2/L3 DBA for schema index changes in production.",
        "resolution": "Fix DB path/bind-address or add composite index.",
        "verification": "Re-run query and confirm latency < 10ms.",
    },
    {
        "id": "rb-service-health",
        "title": "Service Availability & Port Conflict Runbook",
        "category": "System Administration",
        "symptoms": "Monitored service unreachable, exit code 1069, or port already in use.",
        "prerequisites": "Service name or loopback port number.",
        "steps": [
            "Check netstat -ano | Select-String :<port> for port conflicts.",
            "Inspect service state (sc query / systemctl status) and recent logs.",
        ],
        "expected_outputs": "Service active and /health returns HTTP 200.",
        "escalation_criteria": "Escalate to L3 Systems if recurring daemon crashes persist.",
        "resolution": "Resolve port conflict, fix service credentials/config, and restart service.",
        "verification": "Health monitor check returns HTTP 200 Healthy.",
    },
    {
        "id": "rb-app-crash",
        "title": "Application Crash & Unhandled Exception Runbook",
        "category": "Software & Applications",
        "symptoms": "Process terminates unexpectedly, KeyError/AttributeError or TypeError in stderr.",
        "prerequisites": "Application console logs or traceback excerpt (sanitized).",
        "steps": [
            "Locate the exact exception class and failing module/line in traceback.",
            "Check for missing config file, null payload field, or missing Python dependency.",
        ],
        "expected_outputs": "Reproducible request succeeds cleanly with zero unhandled tracebacks.",
        "escalation_criteria": "Escalate to L3 Developer if memory corruption or third-party SDK bug occurs.",
        "resolution": "Add defensive input/null guard or restore missing dependency/config.",
        "verification": "Run smoke test against affected endpoint and inspect logs.",
    },
    {
        "id": "rb-auth-simulated",
        "title": "Authentication & Lockout Triage Runbook (Simulated)",
        "category": "Access & Identity",
        "symptoms": "Repeated login failure, simulated AD lockout (Event ID 4740), or stale token.",
        "prerequisites": "User email/UPN and simulated directory audit log (never handle real passwords).",
        "steps": [
            "Review simulated lockout event to identify source workstation or mobile client.",
            "Confirm user identity before simulating account unlock and MFA token refresh.",
        ],
        "expected_outputs": "User completes simulated login without triggering lockout.",
        "escalation_criteria": "Escalate to Security Ops if brute-force attempts originate from external IP.",
        "resolution": "Clear cached stale credentials on mobile/Wi-Fi clients and unlock account.",
        "verification": "Test login succeeds and no new 4740 events appear within 10 minutes.",
    },
    {
        "id": "rb-printer-network",
        "title": "Network Printer & Spooler Queue Runbook",
        "category": "Hardware & Peripherals",
        "symptoms": "Print jobs stuck in 'Printing' or 'Error' state; printer offline for Floor 2.",
        "prerequisites": "Printer asset tag (e.g. AST-006) and print server queue name.",
        "steps": [
            "Ping printer IP/hostname to confirm L3 network reachability.",
            "Inspect Print Spooler service status and clear stalled SPL/SHD queue files.",
        ],
        "expected_outputs": "Test page prints cleanly and queue count returns to 0.",
        "escalation_criteria": "Escalate to Facilities/Vendor if hardware fuser or paper-feed error persists.",
        "resolution": "Restart Print Spooler, clear stuck job files, and update universal driver.",
        "verification": "Print 1-page test document and confirm status = Ready.",
    },
    {
        "id": "rb-slow-perf",
        "title": "Slow Performance & Resource Exhaustion Runbook",
        "category": "Performance",
        "symptoms": "High response latency (>2s), CPU/disk saturation, or simulated disk-full error.",
        "prerequisites": "Host resource telemetry or query timing output.",
        "steps": [
            "Check disk capacity/inodes and top CPU/memory processes.",
            "Identify blocking I/O, unindexed DB queries, or runaway log rotation.",
        ],
        "expected_outputs": "Free disk > 15%, CPU < 70%, and p95 endpoint latency < 200ms.",
        "escalation_criteria": "Escalate to Infrastructure if storage volume expansion is required.",
        "resolution": "Archive/rotate oversized logs, add DB index, or restart leaked worker.",
        "verification": "Re-measure endpoint response time and confirm normal resource headroom.",
    },
]


def seed_enterprise_data(db: Session) -> None:
    """Idempotently seed fictional assets, monitored lab targets, and demo problems/changes."""
    asset_map: dict[str, Asset] = {}
    for tag, name, atype, os_name, status, dept in FICTIONAL_ASSETS:
        row = db.query(Asset).filter(Asset.asset_tag == tag).first()
        if not row:
            row = Asset(
                asset_tag=tag,
                name=name,
                asset_type=atype,
                operating_system=os_name,
                operational_status=status,
                owner_department=dept,
            )
            db.add(row)
            db.flush()
        asset_map[tag] = row

    for key, name, url, hpath, atag in MONITORED_LAB_TARGETS:
        exists = db.query(MonitoredService).filter(MonitoredService.service_key == key).first()
        if not exists:
            db.add(
                MonitoredService(
                    service_key=key,
                    name=name,
                    target_url=url,
                    health_path=hpath,
                    asset_id=asset_map[atag].id if atag in asset_map else None,
                    auto_create_incident=False,
                    failure_threshold=2,
                    consecutive_failures=0,
                    current_status="Unknown",
                )
            )

    if db.query(Problem).filter(Problem.guest_session_id == "DEMO_SHARED").count() == 0:
        db.add_all([
            Problem(
                problem_number="PRB-2026-0001",
                guest_session_id="DEMO_SHARED",
                title="Recurring Wi-Fi Static DNS Misconfiguration Across Finance Laptops",
                category="Network Connectivity",
                status="Known Error",
                root_cause="Legacy imaging profile left unreachable static DNS 198.51.100.50 on Wi-Fi adapter.",
                workaround="Run ipconfig /flushdns and set DNS to Obtain Automatically.",
                permanent_solution="Update workstation provisioning profile to enforce DHCP DNS.",
                preventive_actions="Add automated DHCP DNS compliance check in onboarding.",
                is_known_error=True,
                asset_id=asset_map["AST-001"].id,
            ),
            Problem(
                problem_number="PRB-2026-0002",
                guest_session_id="DEMO_SHARED",
                title="Department Printer Spooler Wedging on Large PDF Jobs",
                category="Hardware & Peripherals",
                status="Investigating",
                root_cause="Corrupted spooler temporary files on PRT-FL2-01 queue.",
                workaround="Restart Print Spooler and clear spool\\PRINTERS.",
                permanent_solution="Upgrade printer driver to universal v4 driver.",
                preventive_actions="Schedule nightly spooler health verification.",
                is_known_error=False,
                asset_id=asset_map["AST-006"].id,
            ),
        ])

    if db.query(ChangeRequest).filter(ChangeRequest.guest_session_id == "DEMO_SHARED").count() == 0:
        db.add(
            ChangeRequest(
                change_number="CHG-2026-0001",
                guest_session_id="DEMO_SHARED",
                title="Enforce DHCP DNS in Workstation Wi-Fi Profile",
                change_type="Standard",
                description="Remove legacy static DNS entry from Finance laptop Wi-Fi configuration.",
                justification="Eliminates recurring NXDOMAIN incidents (PRB-2026-0001).",
                risk_level="Low",
                impact_assessment="Affects Finance Wi-Fi profile only; zero downtime.",
                implementation_plan="1. Update Wi-Fi profile. 2. Run ipconfig /flushdns. 3. Verify nslookup.",
                rollback_plan="Reapply previous Wi-Fi profile XML if DNS resolution regresses.",
                verification_checklist="nslookup app.example.com returns valid A record.",
                status="Approved (Simulated)",
                approval_note="Simulated CAB approval for educational demonstration.",
            )
        )

    if db.query(ServiceDependency).count() == 0:
        edges = [
            ("AST-001", "AST-004", "routes_via", "Workstation traffic routes via core router."),
            ("AST-001", "AST-005", "depends_on", "Remote Finance access depends on VPN gateway."),
            ("AST-001", "AST-006", "depends_on", "Finance printing depends on Floor 2 printer."),
            ("AST-007", "AST-002", "depends_on", "Ticket API runs on primary application server."),
            ("AST-008", "AST-002", "depends_on", "Reports service runs on primary application server."),
            ("AST-002", "AST-003", "reads_db", "Application server reads and writes MariaDB primary."),
            ("AST-002", "AST-004", "routes_via", "Application server egress routes via core router."),
            ("AST-005", "AST-004", "routes_via", "VPN gateway peers through core router."),
        ]
        for src_tag, tgt_tag, rtype, note in edges:
            if src_tag in asset_map and tgt_tag in asset_map:
                db.add(
                    ServiceDependency(
                        source_asset_id=asset_map[src_tag].id,
                        target_asset_id=asset_map[tgt_tag].id,
                        relationship_type=rtype,
                        is_simulated=True,
                        notes=note,
                    )
                )

    db.commit()
