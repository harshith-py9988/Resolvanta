-- ============================================================================
-- Resolvanta — IT Service Desk & Incident Management SQL Analytics Queries
-- Compatible with MariaDB 10.6+ / MySQL 8+ / TiDB Cloud
-- ============================================================================

-- 1. Total Incidents & Resolution Rate by Status
SELECT
    status,
    COUNT(*) AS incident_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS pct_of_total
FROM incidents
WHERE guest_session_id = 'DEMO_SHARED'
GROUP BY status
ORDER BY incident_count DESC;

-- 2. Mean Time to Resolution (MTTR in Hours) by Priority
SELECT
    priority,
    COUNT(*) AS resolved_count,
    ROUND(AVG(TIMESTAMPDIFF(MINUTE, created_at, resolved_at) / 60.0), 2) AS mttr_hours
FROM incidents
WHERE guest_session_id = 'DEMO_SHARED'
  AND resolved_at IS NOT NULL
GROUP BY priority
ORDER BY FIELD(priority, 'Critical', 'High', 'Medium', 'Low');

-- 3. SLA Compliance & Breach Rate by Category (JOIN with sla_policies)
SELECT
    i.category,
    COUNT(*) AS total_resolved,
    SUM(CASE WHEN i.resolved_at <= i.due_at THEN 1 ELSE 0 END) AS sla_met,
    SUM(CASE WHEN i.resolved_at > i.due_at THEN 1 ELSE 0 END) AS sla_breached,
    ROUND(SUM(CASE WHEN i.resolved_at <= i.due_at THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS sla_compliance_pct
FROM incidents i
LEFT JOIN sla_policies s ON i.sla_policy_id = s.id
WHERE i.guest_session_id = 'DEMO_SHARED'
  AND i.resolved_at IS NOT NULL
GROUP BY i.category
ORDER BY sla_breached DESC;

-- 4. Monthly Incident Trends with Running Cumulative Total (Window Function)
SELECT
    DATE_FORMAT(created_at, '%Y-%m') AS month_key,
    COUNT(*) AS monthly_incidents,
    SUM(COUNT(*)) OVER (ORDER BY DATE_FORMAT(created_at, '%Y-%m')) AS cumulative_incidents
FROM incidents
WHERE guest_session_id = 'DEMO_SHARED'
GROUP BY DATE_FORMAT(created_at, '%Y-%m')
ORDER BY month_key;

-- 5. Support Engineer Performance & Ranking (JOIN + RANK Window Function)
SELECT
    u.full_name AS engineer_name,
    u.department,
    COUNT(i.id) AS total_assigned,
    SUM(CASE WHEN i.status IN ('Resolved', 'Closed') THEN 1 ELSE 0 END) AS total_resolved,
    ROUND(AVG(CASE WHEN i.resolved_at IS NOT NULL THEN TIMESTAMPDIFF(MINUTE, i.created_at, i.resolved_at) / 60.0 END), 2) AS avg_mttr_hours,
    RANK() OVER (ORDER BY SUM(CASE WHEN i.status IN ('Resolved', 'Closed') THEN 1 ELSE 0 END) DESC) AS resolution_rank
FROM users u
INNER JOIN incidents i ON i.assignee_id = u.id
WHERE i.guest_session_id = 'DEMO_SHARED'
GROUP BY u.id, u.full_name, u.department
ORDER BY resolution_rank;

-- 6. Escalation Tier (L1 / L2 / L3) Distribution & MTTR
SELECT
    escalation_level,
    COUNT(*) AS ticket_count,
    ROUND(AVG(TIMESTAMPDIFF(MINUTE, created_at, resolved_at) / 60.0), 2) AS mttr_hours
FROM incidents
WHERE guest_session_id = 'DEMO_SHARED'
GROUP BY escalation_level
ORDER BY escalation_level;

-- 7. Customer Satisfaction (CSAT 1-5) Summary by Category
SELECT
    category,
    COUNT(satisfaction_rating) AS rated_tickets,
    ROUND(AVG(satisfaction_rating), 2) AS avg_csat
FROM incidents
WHERE guest_session_id = 'DEMO_SHARED'
  AND satisfaction_rating IS NOT NULL
GROUP BY category
ORDER BY avg_csat DESC;

-- 8. Business-Hours vs. After-Hours Incident Volume
SELECT
    CASE
        WHEN DAYOFWEEK(created_at) BETWEEN 2 AND 6 AND HOUR(created_at) BETWEEN 8 AND 17
        THEN 'Business Hours (Mon-Fri 08-18 UTC)'
        ELSE 'After Hours / Weekend'
    END AS time_window,
    COUNT(*) AS incident_count
FROM incidents
WHERE guest_session_id = 'DEMO_SHARED'
GROUP BY time_window;

-- 9. Top Reporters by Department (JOIN users)
SELECT
    u.department,
    COUNT(i.id) AS submitted_incidents
FROM incidents i
INNER JOIN users u ON i.reporter_id = u.id
WHERE i.guest_session_id = 'DEMO_SHARED'
GROUP BY u.department
ORDER BY submitted_incidents DESC;

-- 10. Reopened & High-Friction Incidents
SELECT
    ticket_number,
    title,
    priority,
    escalation_level,
    reopened_count
FROM incidents
WHERE reopened_count > 0
ORDER BY reopened_count DESC, created_at DESC
LIMIT 20;

-- ============================================================================
-- EXPLAIN & Index Usage Examples
-- ============================================================================
-- Uses ix_incidents_guest_session_id and ix_incidents_status indexes:
EXPLAIN SELECT id, ticket_number, status, priority
FROM incidents
WHERE guest_session_id = 'DEMO_SHARED' AND status = 'Open';

-- Uses ix_incidents_assignee_id index for engineer workload lookup:
EXPLAIN SELECT assignee_id, COUNT(*) AS active_tickets
FROM incidents
WHERE assignee_id = 5 AND status IN ('Assigned', 'In Progress')
GROUP BY assignee_id;
