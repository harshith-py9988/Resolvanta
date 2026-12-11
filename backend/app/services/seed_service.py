"""Idempotent database seed script for roles, users, SLAs, incidents, lab scenarios, and KB."""

import json
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.models import (
    AuditLog,
    Incident,
    IncidentComment,
    IncidentHistory,
    KnowledgeBaseArticle,
    Permission,
    Role,
    RolePermission,
    SLAPolicy,
    TroubleshootingScenario,
    User,
)

ROLE_DEFINITIONS = {
    "Employee": (
        "End user who can submit support incidents, comment, verify resolutions, and request reopening.",
        ["incident:create", "incident:view_own", "incident:comment", "incident:verify", "incident:reopen", "kb:read", "lab:read"],
    ),
    "Support Engineer": (
        "IT Support specialist who investigates, updates, diagnoses, and resolves incidents.",
        ["incident:create", "incident:view_assigned", "incident:view_all", "incident:assign_self", "incident:update", "incident:resolve", "incident:comment", "kb:read", "lab:read", "dashboard:view"],
    ),
    "Administrator": (
        "Service Desk Administrator with full user, role, incident, KB, analytics, and audit log control.",
        ["incident:create", "incident:view_all", "incident:assign", "incident:update", "incident:resolve", "incident:close", "incident:reopen", "incident:comment", "kb:read", "kb:manage", "lab:read", "dashboard:view", "analytics:view", "analytics:export", "admin:users", "admin:audit"],
    ),
}

PERMISSION_DESCRIPTIONS = {
    "incident:create": "Create new support incidents",
    "incident:view_own": "View own reported incidents",
    "incident:view_assigned": "View incidents assigned to self",
    "incident:view_all": "View all service desk incidents",
    "incident:assign": "Assign incidents to support engineers",
    "incident:assign_self": "Claim unassigned incidents",
    "incident:update": "Update troubleshooting notes and status",
    "incident:resolve": "Document root cause and resolve incidents",
    "incident:verify": "Verify resolved incidents and close them",
    "incident:close": "Close verified incidents",
    "incident:reopen": "Reopen resolved or closed incidents",
    "incident:comment": "Add comments to accessible incidents",
    "kb:read": "Search and read Knowledge Base articles",
    "kb:manage": "Create and edit Knowledge Base articles",
    "lab:read": "Run simulated Troubleshooting Lab scenarios",
    "dashboard:view": "View operational dashboard metrics",
    "analytics:view": "View service desk analytics",
    "analytics:export": "Export analytics CSV reports",
    "admin:users": "Manage users and role assignments",
    "admin:audit": "Review security and activity audit logs",
}

SLA_DEFAULTS = [
    ("Critical", 1, 4, "Business-critical outage affecting multiple users or core services."),
    ("High", 2, 8, "Major disruption to an individual or department workflow."),
    ("Medium", 4, 24, "Standard service issue with available workaround."),
    ("Low", 8, 48, "Minor request or non-urgent technical question."),
]

LAB_SCENARIOS = [
    {
        "slug": "dns-resolution-failure",
        "title": "DNS Resolution Failure (Wi-Fi Connected, No Websites)",
        "category": "Network Connectivity",
        "difficulty": "Beginner",
        "problem_description": "Employee is connected to corporate Wi-Fi and can reach IP addresses, but cannot load any websites by domain name.",
        "symptoms": [
            "Browser shows DNS_PROBE_FINISHED_NXDOMAIN or 'Server IP address could not be found'.",
            "Wi-Fi icon shows connected with valid local IPv4 address.",
            "Direct IP ping to 8.8.8.8 succeeds with low latency.",
        ],
        "diagnostic_commands": [
            {
                "command": "ipconfig /all",
                "platform": "Windows",
                "purpose": "Inspect IPv4 address, default gateway, and configured DNS servers.",
                "simulated_output": "Wireless LAN adapter Wi-Fi:\n   IPv4 Address. . . . . . . . . . . : 192.168.10.42(Preferred)\n   Subnet Mask . . . . . . . . . . . : 255.255.255.0\n   Default Gateway . . . . . . . . . : 192.168.10.1\n   DNS Servers . . . . . . . . . . . : 10.99.99.50 (unreachable)",
            },
            {
                "command": "ping 198.51.100.8",
                "platform": "Cross-Platform",
                "purpose": "Verify raw IPv4 internet reachability bypassing DNS (documentation-safe IP).",
                "simulated_output": "Pinging 198.51.100.8 with 32 bytes of data:\nReply from 198.51.100.8: bytes=32 time=14ms TTL=117\nReply from 198.51.100.8: bytes=32 time=15ms TTL=117\nPackets: Sent = 4, Received = 4, Lost = 0 (0% loss)",
            },
            {
                "command": "nslookup example.com",
                "platform": "Cross-Platform",
                "purpose": "Test domain-to-IP resolution against the active DNS server.",
                "simulated_output": "DNS request timed out.\n    timeout was 2 seconds.\nServer:  UnKnown\nAddress:  10.99.99.50\n\n*** Request to UnKnown timed out",
            },
            {
                "command": "tracert example.com",
                "platform": "Windows",
                "purpose": "Confirm whether hostname resolution fails before routing starts.",
                "simulated_output": "Unable to resolve target system name example.com.",
            },
        ],
        "troubleshooting_steps": [
            "Run ipconfig /all to check assigned DNS server IP.",
            "Ping 8.8.8.8 to confirm Layer 3 internet connectivity is healthy.",
            "Run nslookup example.com to confirm DNS server 10.99.99.50 is timing out.",
            "Flush local DNS cache (ipconfig /flushdns) and renew DHCP lease or switch DNS to 1.1.1.1 / 8.8.8.8.",
        ],
        "root_cause": "Stale/unreachable manual DNS server (10.99.99.50) configured on the Wi-Fi adapter.",
        "recommended_resolution": "Set Wi-Fi adapter DNS to automatic (DHCP) or corporate primary DNS (192.168.10.1 / 8.8.8.8), then run ipconfig /flushdns.",
        "verification_procedure": "Re-run nslookup example.com (returns valid A record) and load https://example.com in browser.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "dhcp-apipa-lease-failure",
        "title": "DHCP Lease Failure (169.254.x.x APIPA Address)",
        "category": "Network Connectivity",
        "difficulty": "Beginner",
        "problem_description": "Workstation shows 'No Internet' on Ethernet and cannot reach internal file servers or the default gateway.",
        "symptoms": [
            "Ethernet adapter receives an APIPA address (169.254.44.18).",
            "Default Gateway field is blank.",
            "Unable to ping local router or internal resources.",
        ],
        "diagnostic_commands": [
            {
                "command": "ipconfig /all",
                "platform": "Windows",
                "purpose": "Check DHCP status and current IPv4 assignment.",
                "simulated_output": "Ethernet adapter Ethernet0:\n   DHCP Enabled. . . . . . . . . . . : Yes\n   Autoconfiguration IPv4 Address. . : 169.254.44.18(Preferred)\n   Subnet Mask . . . . . . . . . . . : 255.255.0.0\n   Default Gateway . . . . . . . . . :",
            },
            {
                "command": "ipconfig /release && ipconfig /renew",
                "platform": "Windows",
                "purpose": "Request a fresh IPv4 lease from the DHCP server.",
                "simulated_output": "An error occurred while renewing interface Ethernet0 : unable to contact your DHCP server. Request has timed out.",
            },
        ],
        "troubleshooting_steps": [
            "Verify physical link lights and VLAN port assignment on the access switch.",
            "Check DHCP scope exhaustion on the DHCP server.",
            "Run ipconfig /release and ipconfig /renew after confirming switch port VLAN.",
        ],
        "root_cause": "DHCP scope on VLAN 20 was 100% exhausted due to stale 7-day leases.",
        "recommended_resolution": "Reclaim expired leases / expand DHCP scope and reduce lease time to 24 hours, then renew client lease.",
        "verification_procedure": "Confirm client receives 10.20.1.x IP with valid gateway and can ping 10.20.1.1.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "internet-connectivity-gateway-drop",
        "title": "Internet Connectivity Outage (Gateway Unreachable)",
        "category": "Network Connectivity",
        "difficulty": "Intermediate",
        "problem_description": "User has a valid static IP but cannot reach any external or internal subnets.",
        "symptoms": [
            "Ping to default gateway 10.10.5.1 returns 'Destination host unreachable' or 'Request timed out'.",
            "All web and cloud apps fail to connect.",
        ],
        "diagnostic_commands": [
            {
                "command": "ping 10.10.5.1",
                "platform": "Cross-Platform",
                "purpose": "Test reachability to the default gateway.",
                "simulated_output": "Request timed out.\nRequest timed out.\nPackets: Sent = 4, Received = 0, Lost = 4 (100% loss)",
            },
            {
                "command": "arp -a",
                "platform": "Cross-Platform",
                "purpose": "Check if gateway MAC address is resolved in ARP cache.",
                "simulated_output": "Interface: 10.10.5.88 --- 0x6\n  10.10.5.1             00-00-00-00-00-00     invalid",
            },
        ],
        "troubleshooting_steps": [
            "Check ARP resolution for default gateway.",
            "Inspect subnet mask and gateway IP for typos (e.g., wrong VLAN or wrong gateway).",
            "Test with a known-good patch cable or port.",
        ],
        "root_cause": "Wrong static subnet mask (255.255.255.128 instead of 255.255.255.0) placed gateway outside local subnet.",
        "recommended_resolution": "Correct subnet mask to 255.255.255.0 or switch interface back to DHCP.",
        "verification_procedure": "Ping 10.10.5.1 and 8.8.8.8 with 0% packet loss.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "wifi-connectivity-auth-drop",
        "title": "Wi-Fi Connectivity Drops (802.1X / Profile Mismatch)",
        "category": "Network Connectivity",
        "difficulty": "Intermediate",
        "problem_description": "Laptop repeatedly disconnects from corporate Wi-Fi every few minutes with 'Can't connect to this network'.",
        "symptoms": [
            "Wi-Fi connects briefly then drops.",
            "Other devices on the same access point remain stable.",
        ],
        "diagnostic_commands": [
            {
                "command": "netsh wlan show interfaces",
                "platform": "Windows",
                "purpose": "Inspect Wi-Fi signal strength, channel, and authentication state.",
                "simulated_output": "State                  : disconnecting\nSSID                   : Corp-Secure\nSignal                 : 84%\nAuthentication         : WPA2-Enterprise\nReason                 : 802.1X authentication failed",
            }
        ],
        "troubleshooting_steps": [
            "Check signal strength and driver version via netsh wlan show interfaces.",
            "Forget cached Corp-Secure Wi-Fi profile and re-authenticate with updated AD password.",
        ],
        "root_cause": "Cached Wi-Fi credentials did not match user's recently changed Active Directory password.",
        "recommended_resolution": "Remove stale WLAN profile (netsh wlan delete profile name=\"Corp-Secure\") and reconnect with current credentials.",
        "verification_procedure": "Verify steady connection for 15+ minutes and access to intranet.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "vpn-connection-failure",
        "title": "VPN Connection Failure (TLS Handshake / Port Blocked)",
        "category": "VPN & Remote Access",
        "difficulty": "Intermediate",
        "problem_description": "Remote employee cannot connect to the corporate VPN client from home hotel Wi-Fi.",
        "symptoms": [
            "VPN client hangs at 'Connecting...' then fails with 'Gateway unreachable on UDP 1194 / TCP 443'.",
            "Regular internet browsing works.",
        ],
        "diagnostic_commands": [
            {
                "command": "Test-NetConnection vpn.company.local -Port 443",
                "platform": "Windows",
                "purpose": "Verify TCP connectivity to VPN gateway port 443.",
                "simulated_output": "ComputerName     : vpn.company.local\nRemotePort       : 443\nTcpTestSucceeded : False\nWARNING: TCP connect to (203.0.113.10 : 443) failed",
            },
            {
                "command": "nslookup vpn.company.local",
                "platform": "Cross-Platform",
                "purpose": "Confirm VPN hostname resolves to expected public IP.",
                "simulated_output": "Name:    vpn.company.local\nAddress:  203.0.113.10",
            },
        ],
        "troubleshooting_steps": [
            "Confirm VPN gateway DNS resolves properly.",
            "Test UDP/TCP port reachability; hotel Wi-Fi often blocks UDP 1194.",
            "Switch VPN profile to TCP 443 fallback or test via mobile hotspot.",
        ],
        "root_cause": "Hotel captive-portal firewall blocked outbound UDP 1194 traffic.",
        "recommended_resolution": "Switch VPN client transport protocol to TCP 443 fallback profile and verify user MFA token.",
        "verification_procedure": "VPN tunnel establishes and internal resource 10.0.10.5 responds to ping.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "user-login-account-locked",
        "title": "User Login Failure (Account Locked Out in AD)",
        "category": "Identity & Access",
        "difficulty": "Beginner",
        "problem_description": "Employee receives 'The referenced account is currently locked out and may not be logged on to' at Windows sign-in.",
        "symptoms": [
            "Valid password rejected with account lockout message.",
            "User recently changed password while logged in on a mobile mail app.",
        ],
        "diagnostic_commands": [
            {
                "command": "net user j.doe /domain",
                "platform": "Windows",
                "purpose": "Check account active/locked status and bad password count.",
                "simulated_output": "User name                    j.doe\nAccount active               Locked\nPassword last set            2026-11-25 08:15:00\nLast logon                   2026-11-24 18:02:11",
            }
        ],
        "troubleshooting_steps": [
            "Verify user identity via secondary verification.",
            "Check lockout source in Domain Controller Security Event ID 4740.",
            "Update cached password on mobile mail client, then unlock AD account.",
        ],
        "root_cause": "Mobile email client repeatedly retried old password after password rotation, triggering 5-attempt lockout threshold.",
        "recommended_resolution": "Re-authenticate mobile mail app with new password and unlock user account in Active Directory.",
        "verification_procedure": "User logs into Windows workstation successfully and no new Event 4740 lockouts appear.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "password-reset-sspr-sync-issue",
        "title": "Password Reset Issue (SSPR / MFA Token Desync)",
        "category": "Identity & Access",
        "difficulty": "Beginner",
        "problem_description": "User reset their password via Self-Service Password Reset, but desktop login still rejects the new password.",
        "symptoms": [
            "Web portal accepts new password.",
            "Offline/remote laptop login only accepts the old password.",
        ],
        "diagnostic_commands": [
            {
                "command": "nltest /dsgetdc:CORP",
                "platform": "Windows",
                "purpose": "Verify whether the laptop can reach an Active Directory Domain Controller.",
                "simulated_output": "Getting DC name failed: Status = 1355 0x54b ERROR_NO_SUCH_DOMAIN",
            }
        ],
        "troubleshooting_steps": [
            "Confirm laptop is off-network and using cached Windows credentials.",
            "Have user sign in with previous password, connect to VPN, and lock/unlock Windows (Win+L) to sync new hash.",
        ],
        "root_cause": "Laptop was disconnected from corporate network/VPN during cloud password reset, so local cached credentials were not updated.",
        "recommended_resolution": "Sign in with cached password, connect VPN, then lock and unlock workstation with the new password.",
        "verification_procedure": "nltest /dsgetdc:CORP succeeds over VPN and new password unlocks workstation.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "printer-connectivity-spooler",
        "title": "Printer Connectivity Problem (Offline / Stuck Spooler)",
        "category": "Hardware & Peripherals",
        "difficulty": "Beginner",
        "problem_description": "Department network printer shows 'Offline' and print jobs stay stuck in the queue.",
        "symptoms": [
            "Jobs remain in 'Spooling' or 'Error - Printing' state.",
            "Printer IP is reachable from the network.",
        ],
        "diagnostic_commands": [
            {
                "command": "ping 192.168.50.25",
                "platform": "Cross-Platform",
                "purpose": "Verify network printer IP reachability.",
                "simulated_output": "Reply from 192.168.50.25: bytes=32 time=3ms TTL=64",
            },
            {
                "command": "sc query spooler",
                "platform": "Windows",
                "purpose": "Check Windows Print Spooler service state.",
                "simulated_output": "SERVICE_NAME: spooler\n        STATE              : 4  RUNNING",
            },
        ],
        "troubleshooting_steps": [
            "Ping printer IP to confirm network connectivity.",
            "Stop Print Spooler, clear corrupted files in C:\\Windows\\System32\\spool\\PRINTERS, and restart Spooler.",
            "Disable SNMP Status Enabled if port shows false offline.",
        ],
        "root_cause": "Corrupted PDF print job wedged the local Windows Print Spooler queue.",
        "recommended_resolution": "Run net stop spooler, delete stuck files in spool\\PRINTERS, then net start spooler.",
        "verification_procedure": "Print Windows test page successfully.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "slow-computer-performance",
        "title": "Slow Computer Performance (High CPU & Disk Thrashing)",
        "category": "Endpoint Performance",
        "difficulty": "Intermediate",
        "problem_description": "Laptop takes 10+ minutes to boot and freezes when opening browser tabs or Excel.",
        "symptoms": [
            "Mouse cursor stutters; apps show 'Not Responding'.",
            "Fan runs at maximum speed continuously.",
        ],
        "diagnostic_commands": [
            {
                "command": "wmic cpu get loadpercentage",
                "platform": "Windows",
                "purpose": "Check current CPU utilization.",
                "simulated_output": "LoadPercentage\n99",
            },
            {
                "command": "tasklist /fi \"STATUS eq RUNNING\" /v",
                "platform": "Windows",
                "purpose": "Identify top memory/CPU consuming processes.",
                "simulated_output": "Image Name                     PID Mem Usage   CPU Time\nsearchindexer.exe             4112 1,842,100 K 04:12:33\nchrome.exe                    8820 2,410,500 K 01:45:10",
            },
        ],
        "troubleshooting_steps": [
            "Inspect CPU, RAM, and Disk utilization.",
            "Identify runaway background indexing or conflicting endpoint agents.",
            "Rebuild corrupted Windows Search index and disable unnecessary startup apps.",
        ],
        "root_cause": "Corrupted Windows Search index database caused searchindexer.exe to loop at 99% CPU/Disk.",
        "recommended_resolution": "Stop WSearch service, rebuild the search index via Indexing Options, and reboot.",
        "verification_procedure": "Idle CPU drops below 10% and applications launch in under 3 seconds.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "software-installation-failure",
        "title": "Software Installation Failure (MSI Error 1603 / Permissions)",
        "category": "Software & Applications",
        "difficulty": "Intermediate",
        "problem_description": "Standard user fails to install approved productivity tool with 'Fatal error during installation (Error 1603)'.",
        "symptoms": [
            "Installer rolls back at 80% progress.",
            "Standard user lacks local Administrator rights.",
        ],
        "diagnostic_commands": [
            {
                "command": "msiexec /i app.msi /l*v install.log",
                "platform": "Windows",
                "purpose": "Capture verbose MSI installation log to locate exact failure.",
                "simulated_output": "MSI (s): Error 1925. You do not have sufficient privileges to complete this installation for all users of the machine.",
            }
        ],
        "troubleshooting_steps": [
            "Review verbose MSI log for exact error code (Error 1925 / 1603).",
            "Verify software is on approved catalog and deploy via elevated admin session or Software Center.",
        ],
        "root_cause": "Per-machine MSI installer required local Administrator privileges not held by standard user.",
        "recommended_resolution": "Deploy package using elevated IT Admin credentials or enterprise software deployment tool.",
        "verification_procedure": "Application installs cleanly with exit code 0 and launches for the user.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "insufficient-disk-space",
        "title": "Insufficient Disk Space (C: Drive 99% Full)",
        "category": "Endpoint Performance",
        "difficulty": "Beginner",
        "problem_description": "User cannot save files or install Windows updates due to 'Not enough disk space on C:'.",
        "symptoms": [
            "C: drive shows 120 MB free out of 256 GB.",
            "Outlook and Teams fail to sync.",
        ],
        "diagnostic_commands": [
            {
                "command": "wmic logicaldisk get size,freespace,caption",
                "platform": "Windows",
                "purpose": "Check free space across all local drives.",
                "simulated_output": "Caption  FreeSpace     Size\nC:       125829120     254803968000",
            },
            {
                "command": "df -h",
                "platform": "Linux",
                "purpose": "Check filesystem disk usage on Linux hosts.",
                "simulated_output": "Filesystem      Size  Used Avail Use% Mounted on\n/dev/sda1       100G   99G  1.0G  99% /",
            },
        ],
        "troubleshooting_steps": [
            "Measure free disk space and locate largest folders (e.g., Windows\\Temp, SoftwareDistribution, old crash dumps).",
            "Run Disk Cleanup / cleanmgr and purge old log/temp files safely.",
        ],
        "root_cause": "68 GB of stale application crash dumps and Windows Update cache accumulated in C:\\Windows\\Temp.",
        "recommended_resolution": "Safely clear C:\\Windows\\Temp, empty Recycle Bin, and run Storage Sense / Disk Cleanup.",
        "verification_procedure": "C: drive shows >65 GB free and Outlook/Windows Update resume normally.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "file-folder-permission-denied",
        "title": "File & Folder Permission Issue (Access Denied on Shared Drive)",
        "category": "Identity & Access",
        "difficulty": "Intermediate",
        "problem_description": "Finance analyst receives 'Access is Denied' when opening the Q4_Reports shared folder.",
        "symptoms": [
            "User can browse parent Finance share but not Q4_Reports subfolder.",
            "Colleagues in Finance-Editors group can open it.",
        ],
        "diagnostic_commands": [
            {
                "command": "whoami /groups",
                "platform": "Windows",
                "purpose": "Check user's active security group memberships.",
                "simulated_output": "GROUP INFORMATION\nCORP\\Domain Users\nCORP\\Finance-Readers",
            },
            {
                "command": "icacls \\\\fileserver\\Finance\\Q4_Reports",
                "platform": "Windows",
                "purpose": "Inspect NTFS Access Control List on target folder.",
                "simulated_output": "CORP\\Finance-Editors:(OI)(CI)(M)\nCORP\\Domain Admins:(OI)(CI)(F)",
            },
        ],
        "troubleshooting_steps": [
            "Check user's group membership with whoami /groups.",
            "Inspect NTFS ACLs on the target folder with icacls.",
            "Request manager approval, add user to Finance-Editors, and have user sign out/in to refresh Kerberos token.",
        ],
        "root_cause": "User was only in Finance-Readers, whereas Q4_Reports had explicit NTFS permissions restricted to Finance-Editors.",
        "recommended_resolution": "Add user to CORP\\Finance-Editors after manager approval and refresh Kerberos ticket (klist purge / re-login).",
        "verification_procedure": "User opens \\\\fileserver\\Finance\\Q4_Reports and saves a test file.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "windows-service-failure",
        "title": "Windows Service Failure (Stopped Critical Agent)",
        "category": "System Administration",
        "difficulty": "Intermediate",
        "problem_description": "Endpoint backup client reports 'Service Not Running' on a Windows workstation.",
        "symptoms": [
            "Scheduled backups have failed for 3 days.",
            "Backup tray icon shows red X.",
        ],
        "diagnostic_commands": [
            {
                "command": "sc query BackupAgentSvc",
                "platform": "Windows",
                "purpose": "Check current state and exit code of the Windows service.",
                "simulated_output": "SERVICE_NAME: BackupAgentSvc\n        STATE              : 1  STOPPED\n        WIN32_EXIT_CODE    : 1069  (0x42d) The service did not start due to a logon failure.",
            }
        ],
        "troubleshooting_steps": [
            "Query service status and Win32 exit code via sc query.",
            "Exit code 1069 indicates expired service account password.",
            "Update service logon credentials or switch to Managed Service Account and start service.",
        ],
        "root_cause": "Service account password expired, causing Windows Service Control Manager error 1069.",
        "recommended_resolution": "Update service account password in services.msc (or gMSA) and run net start BackupAgentSvc.",
        "verification_procedure": "sc query BackupAgentSvc shows STATE: 4 RUNNING and manual backup test succeeds.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "linux-service-failure",
        "title": "Linux Service Failure (systemd Unit Crash / Port Conflict)",
        "category": "System Administration",
        "difficulty": "Advanced",
        "problem_description": "Internal nginx reverse proxy on Ubuntu server failed to start after a configuration update.",
        "symptoms": [
            "Internal web portal returns 502/Connection Refused.",
            "systemctl status nginx reports 'failed'.",
        ],
        "diagnostic_commands": [
            {
                "command": "systemctl status nginx --no-pager",
                "platform": "Linux",
                "purpose": "Inspect systemd unit status and recent exit reason.",
                "simulated_output": "● nginx.service - A high performance web server\n   Active: failed (Result: exit-code)\n   Main PID: 2145 (code=exited, status=1/FAILURE)",
            },
            {
                "command": "nginx -t",
                "platform": "Linux",
                "purpose": "Validate nginx configuration syntax.",
                "simulated_output": "nginx: [emerg] unknown directive \"prox_pass\" in /etc/nginx/sites-enabled/portal.conf:14\nnginx: configuration file /etc/nginx/nginx.conf test failed",
            },
        ],
        "troubleshooting_steps": [
            "Run systemctl status nginx and journalctl -u nginx -n 30.",
            "Validate configuration syntax with nginx -t.",
            "Fix typo ('prox_pass' -> 'proxy_pass'), re-test with nginx -t, and restart service.",
        ],
        "root_cause": "Typo 'prox_pass' instead of 'proxy_pass' in /etc/nginx/sites-enabled/portal.conf.",
        "recommended_resolution": "Correct directive to proxy_pass, run nginx -t (syntax ok), then systemctl restart nginx.",
        "verification_procedure": "systemctl is-active nginx returns 'active' and curl -I http://localhost returns HTTP 200.",
        "expected_final_status": "Resolved",
    },
    {
        "slug": "application-connectivity-db-port",
        "title": "Application Connectivity Problem (Database Port / Firewall)",
        "category": "Software & Applications",
        "difficulty": "Advanced",
        "problem_description": "Internal inventory app throws 'Can't connect to MySQL server on 10.0.20.15:3306 (110)'.",
        "symptoms": [
            "App server loads login page but fails on form submission.",
            "Database server is up and running.",
        ],
        "diagnostic_commands": [
            {
                "command": "nc -zv 10.0.20.15 3306",
                "platform": "Linux",
                "purpose": "Test TCP reachability to database port 3306.",
                "simulated_output": "nc: connect to 10.0.20.15 port 3306 (tcp) failed: Connection timed out",
            },
            {
                "command": "ss -tlnp | grep 3306",
                "platform": "Linux",
                "purpose": "Check which IP address the DB server is listening on.",
                "simulated_output": "LISTEN 0 128 127.0.0.1:3306 0.0.0.0:*",
            },
        ],
        "troubleshooting_steps": [
            "Test TCP port 3306 from app server using nc -zv or Test-NetConnection.",
            "Check DB bind-address on the database host using ss -tlnp.",
            "Update bind-address or firewall rule to permit app server subnet only.",
        ],
        "root_cause": "Database server was bound to 127.0.0.1 only after a config reset, rejecting app server connections.",
        "recommended_resolution": "Bind DB to private interface 10.0.20.15, restrict firewall to app server IP, and restart DB service.",
        "verification_procedure": "nc -zv 10.0.20.15 3306 succeeds and app login completes cleanly.",
        "expected_final_status": "Resolved",
    },
]

KB_ARTICLES = [
    {
        "slug": "kb-dns-wifi-troubleshooting",
        "title": "Resolving DNS Failures When Connected to Wi-Fi",
        "category": "Network Connectivity",
        "summary": "Step-by-step guide to diagnose why a connected device can ping IP addresses but cannot open websites.",
        "symptoms": "Browser shows NXDOMAIN or 'Server IP address could not be found' while Wi-Fi shows Connected.",
        "diagnostic_steps": "1. Check assigned DNS servers.\n2. Ping 8.8.8.8 to isolate Layer 3 vs DNS.\n3. Test domain lookup with nslookup.",
        "windows_commands": "ipconfig /all\nipconfig /flushdns\nnslookup example.com\nnetsh int ip reset",
        "linux_commands": "resolvectl status\ndig example.com\nsudo systemd-resolve --flush-caches",
        "networking_commands": "ping 8.8.8.8\nnslookup example.com 8.8.8.8\ntracert example.com",
        "resolution_steps": "1. Remove stale static DNS entries and set DNS to Obtain Automatically (DHCP).\n2. Flush local DNS resolver cache.\n3. Renew DHCP lease if needed.",
        "verification_steps": "Confirm nslookup example.com resolves an IP address and websites load in the browser.",
    },
    {
        "slug": "kb-dhcp-apipa-recovery",
        "title": "Fixing 169.254.x.x (APIPA) and DHCP Lease Errors",
        "category": "Network Connectivity",
        "summary": "How to troubleshoot workstations receiving self-assigned 169.254.x.x addresses.",
        "symptoms": "No internet or intranet access; ipconfig shows Autoconfiguration IPv4 Address 169.254.x.x.",
        "diagnostic_steps": "1. Verify physical link / switch port.\n2. Release and renew DHCP lease.\n3. Check DHCP server scope availability.",
        "windows_commands": "ipconfig /all\nipconfig /release\nipconfig /renew",
        "linux_commands": "ip addr show\nsudo dhclient -r && sudo dhclient",
        "networking_commands": "ping <default-gateway>\narp -a",
        "resolution_steps": "1. Verify VLAN/port patching.\n2. Free exhausted DHCP leases.\n3. Run ipconfig /renew.",
        "verification_steps": "Confirm valid corporate IPv4 address, subnet mask, and default gateway.",
    },
    {
        "slug": "kb-vpn-connectivity-checklist",
        "title": "VPN Connection Failures & Port Fallback Checklist",
        "category": "VPN & Remote Access",
        "summary": "Diagnose VPN handshake timeouts on home, hotel, or restricted networks.",
        "symptoms": "VPN client hangs at Connecting or reports TLS handshake timeout.",
        "diagnostic_steps": "1. Verify base internet works.\n2. Resolve VPN gateway hostname.\n3. Test TCP 443 / UDP 1194 reachability.",
        "windows_commands": "Test-NetConnection vpn.company.local -Port 443\nroute print",
        "linux_commands": "nc -zv vpn.company.local 443\nip route show",
        "networking_commands": "nslookup vpn.company.local\ntracert vpn.company.local",
        "resolution_steps": "1. Switch VPN transport to TCP 443 fallback when UDP is blocked.\n2. Verify MFA token time sync.\n3. Reconnect tunnel.",
        "verification_steps": "Verify tunnel status is Connected and internal hosts respond.",
    },
    {
        "slug": "kb-windows-linux-service-recovery",
        "title": "Diagnosing Failed Windows & Linux System Services",
        "category": "System Administration",
        "summary": "Quick reference for inspecting stopped services, exit codes, and configuration syntax errors.",
        "symptoms": "Dependent applications fail to start or return 502/Connection Refused.",
        "diagnostic_steps": "1. Query service status.\n2. Inspect recent system logs.\n3. Validate config files before restarting.",
        "windows_commands": "sc query <ServiceName>\nnet start <ServiceName>\nGet-EventLog -LogName System -Newest 20",
        "linux_commands": "systemctl status <service>\njournalctl -u <service> -n 50 --no-pager\nsudo systemctl restart <service>",
        "networking_commands": "ss -tlnp\nnetstat -ano",
        "resolution_steps": "1. Fix expired service credentials (Windows 1069) or config syntax errors (Linux).\n2. Restart service cleanly.",
        "verification_steps": "Confirm service state is RUNNING / active and listening on expected port.",
    },
    {
        "slug": "kb-disk-space-and-permissions",
        "title": "Disk Space Exhaustion & File Permission Troubleshooting",
        "category": "Endpoint Performance",
        "summary": "Commands to audit disk space, locate large temp files, and verify NTFS/POSIX permissions.",
        "symptoms": "Low disk warnings, failed updates, or Access Denied errors on shared folders.",
        "diagnostic_steps": "1. Check free space across volumes.\n2. Inspect user group memberships and folder ACLs.",
        "windows_commands": "wmic logicaldisk get size,freespace,caption\nwhoami /groups\nicacls <folder_path>",
        "linux_commands": "df -h\ndu -sh /* 2>/dev/null\nls -la <path>",
        "networking_commands": "net use",
        "resolution_steps": "1. Safely purge stale temp/update caches.\n2. Assign least-privilege group permissions and refresh user token.",
        "verification_steps": "Confirm >15% free disk space and successful read/write access.",
    },
]


def seed_database(db: Session) -> None:
    """Populate initial roles, permissions, SLAs, users, incidents, scenarios, and KB."""
    # 1. Roles & Permissions
    perm_map: dict[str, Permission] = {}
    for code, desc in PERMISSION_DESCRIPTIONS.items():
        perm = db.query(Permission).filter(Permission.code == code).first()
        if not perm:
            perm = Permission(code=code, description=desc)
            db.add(perm)
            db.flush()
        perm_map[code] = perm

    role_map: dict[str, Role] = {}
    for role_name, (desc, perm_codes) in ROLE_DEFINITIONS.items():
        role = db.query(Role).filter(Role.name == role_name).first()
        if not role:
            role = Role(name=role_name, description=desc)
            db.add(role)
            db.flush()
        role_map[role_name] = role
        existing_codes = {
            rp.permission.code for rp in db.query(RolePermission).filter(RolePermission.role_id == role.id).all()
        }
        for code in perm_codes:
            if code not in existing_codes:
                db.add(RolePermission(role_id=role.id, permission_id=perm_map[code].id))

    # 2. SLA Policies
    sla_map: dict[str, SLAPolicy] = {}
    for priority, resp_h, res_h, desc in SLA_DEFAULTS:
        sla = db.query(SLAPolicy).filter(SLAPolicy.priority == priority).first()
        if not sla:
            sla = SLAPolicy(priority=priority, response_hours=resp_h, resolution_hours=res_h, description=desc)
            db.add(sla)
            db.flush()
        sla_map[priority] = sla

    # 3. Default Users (if none exist)
    demo_users = [
        ("Aarav Mehta", "employee@resolvanta.local", "EmployeePass123!", "Employee", "Finance"),
        ("Priya Nair", "engineer@resolvanta.local", "EngineerPass123!", "Support Engineer", "IT Support"),
        ("Harshith Admin", "admin@resolvanta.local", "AdminPass123!", "Administrator", "IT Operations"),
        ("Guest Workspace", "guest@resolvanta.local", secrets.token_urlsafe(32), "Employee", "Guest Session"),
    ]
    user_map: dict[str, User] = {}
    for full_name, email, pwd, role_name, dept in demo_users:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            user = User(
                full_name=full_name,
                email=email,
                password_hash=hash_password(pwd),
                role_id=role_map[role_name].id,
                department=dept,
                is_active=True,
            )
            db.add(user)
            db.flush()
        user_map[email] = user

    # 4. Troubleshooting Scenarios (15 realistic IT support simulations)
    for item in LAB_SCENARIOS:
        exists = db.query(TroubleshootingScenario).filter(TroubleshootingScenario.slug == item["slug"]).first()
        if not exists:
            db.add(
                TroubleshootingScenario(
                    slug=item["slug"],
                    title=item["title"],
                    category=item["category"],
                    difficulty=item["difficulty"],
                    problem_description=item["problem_description"],
                    symptoms_json=json.dumps(item["symptoms"]),
                    diagnostic_commands_json=json.dumps(item["diagnostic_commands"]),
                    troubleshooting_steps_json=json.dumps(item["troubleshooting_steps"]),
                    root_cause=item["root_cause"],
                    recommended_resolution=item["recommended_resolution"],
                    verification_procedure=item["verification_procedure"],
                    expected_final_status=item["expected_final_status"],
                )
            )

    # 5. Knowledge Base Articles
    admin_user = user_map["admin@resolvanta.local"]
    for art in KB_ARTICLES:
        exists = db.query(KnowledgeBaseArticle).filter(KnowledgeBaseArticle.slug == art["slug"]).first()
        if not exists:
            db.add(
                KnowledgeBaseArticle(
                    slug=art["slug"],
                    title=art["title"],
                    category=art["category"],
                    summary=art["summary"],
                    symptoms=art["symptoms"],
                    diagnostic_steps=art["diagnostic_steps"],
                    windows_commands=art["windows_commands"],
                    linux_commands=art["linux_commands"],
                    networking_commands=art["networking_commands"],
                    resolution_steps=art["resolution_steps"],
                    verification_steps=art["verification_steps"],
                    author_id=admin_user.id,
                    is_published=True,
                )
            )

    # 6. Sample Incidents (if none exist)
    if db.query(Incident).count() == 0:
        now = datetime.now(UTC)
        emp = user_map["employee@resolvanta.local"]
        eng = user_map["engineer@resolvanta.local"]

        samples = [
            Incident(
                ticket_number="INC-2026-0001",
                title="Unable to access websites despite being connected to Wi-Fi",
                description="Laptop connects to Corp-WiFi with full signal, but every website fails with DNS_PROBE_FINISHED_NXDOMAIN.",
                category="Network Connectivity",
                subcategory="DNS",
                priority="High",
                severity="Major",
                status="Open",
                reporter_id=emp.id,
                sla_policy_id=sla_map["High"].id,
                due_at=now + timedelta(hours=8),
                created_at=now - timedelta(hours=2),
            ),
            Incident(
                ticket_number="INC-2026-0002",
                title="VPN client times out from remote hotel network",
                description="VPN hangs at Connecting when working from hotel Wi-Fi.",
                category="VPN & Remote Access",
                subcategory="Tunnel",
                priority="High",
                severity="Moderate",
                status="In Progress",
                reporter_id=emp.id,
                assignee_id=eng.id,
                sla_policy_id=sla_map["High"].id,
                due_at=now - timedelta(hours=1),  # Intentionally overdue sample for dashboard visibility
                troubleshooting_notes="Ran Test-NetConnection on port 443 and UDP 1194; hotel blocks UDP 1194.",
                created_at=now - timedelta(hours=10),
            ),
            Incident(
                ticket_number="INC-2026-0003",
                title="Account locked out after mobile email password change",
                description="Workstation sign-in shows account locked out.",
                category="Identity & Access",
                subcategory="Active Directory",
                priority="Medium",
                severity="Moderate",
                status="Closed",
                reporter_id=emp.id,
                assignee_id=eng.id,
                sla_policy_id=sla_map["Medium"].id,
                due_at=now + timedelta(hours=12),
                troubleshooting_notes="Checked Event ID 4740; mobile mail client held old password.",
                root_cause="Cached old password on mobile mail app triggered AD lockout threshold.",
                resolution_summary="Updated mobile mail credentials and unlocked AD account.",
                verification_notes="User confirmed workstation login succeeded.",
                resolved_at=now - timedelta(hours=3),
                closed_at=now - timedelta(hours=2),
                created_at=now - timedelta(hours=8),
            ),
        ]
        for inc in samples:
            db.add(inc)
            db.flush()
            db.add(
                IncidentHistory(
                    incident_id=inc.id,
                    actor_id=emp.id,
                    from_status=None,
                    to_status=inc.status,
                    action="SEEDED",
                    note=f"Initial sample incident ({inc.status})",
                )
            )
            db.add(
                IncidentComment(
                    incident_id=inc.id,
                    author_id=emp.id,
                    body="Submitted initial incident details for IT support review.",
                    is_internal=False,
                )
            )

        db.add(
            AuditLog(
                actor_id=admin_user.id,
                actor_email=admin_user.email,
                action="SYSTEM_SEED",
                resource_type="database",
                resource_id="resolvanta_local",
                detail="Seeded initial roles, SLAs, users, 15 lab scenarios, 5 KB articles, and 3 sample incidents.",
                status="SUCCESS",
            )
        )

    db.commit()

    from app.services.enterprise_seed import seed_enterprise_data

    seed_enterprise_data(db)
