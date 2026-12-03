-- =============================================================================
-- 01. Claims by current status
-- Business question: how many claims are currently in each status?
-- Note: the current status is the history record with ended_at IS NULL
--       (served by the partial index ix_claim_status_history_current_status).
-- =============================================================================

SELECT s.code   AS status,
       COUNT(*) AS claims
FROM claim_status_history h
JOIN status s ON s.id = h.status_id
WHERE h.ended_at IS NULL
GROUP BY s.code
ORDER BY claims DESC;

-- Sample result (demo data, snapshot 2026-11-30):
-- status           | claims
-- -----------------+-------
-- CLOSED           |    262
-- IN_PROGRESS      |     16
-- REJECTED         |     15
-- RESOLVED         |      3
-- OPEN             |      3
-- PENDING_CUSTOMER |      1
-- ASSIGNED         |      1
