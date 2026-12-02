-- =============================================================================
-- V2: reference data (catalogs) needed in every environment, production included.
-- The API only reads these catalogs (CMS-114), so they are loaded here.
-- Demo data (customers, employees, claims) is NOT here: it lives in db/seed and
-- is loaded only with the "dev" profile.
-- =============================================================================

INSERT INTO service_type (name) VALUES
    ('MOBILE'),
    ('INTERNET'),
    ('TV'),
    ('LANDLINE');

INSERT INTO department (code, name) VALUES
    ('TECH',    'Technical Support'),
    ('BILLING', 'Billing'),
    ('SALES',   'Sales');

-- default_priority is the priority a new claim gets (FR-04); BR-01 turns it into SLA hours.
INSERT INTO claim_category (code, name, department_id, default_priority)
SELECT v.code, v.name, d.id, v.default_priority
FROM (VALUES
    ('SERVICE_OUTAGE',       'Service outage',       'TECH',    'CRITICAL'),
    ('NO_SIGNAL',            'No signal',            'TECH',    'HIGH'),
    ('EQUIPMENT_FAILURE',    'Equipment failure',    'TECH',    'HIGH'),
    ('SLOW_INTERNET',        'Slow internet',        'TECH',    'MEDIUM'),
    ('INSTALLATION_ISSUE',   'Installation issue',   'TECH',    'MEDIUM'),
    ('BILLING_ERROR',        'Billing error',        'BILLING', 'HIGH'),
    ('DUPLICATE_CHARGE',     'Duplicate charge',     'BILLING', 'HIGH'),
    ('REFUND_REQUEST',       'Refund request',       'BILLING', 'MEDIUM'),
    ('PLAN_CHANGE',          'Plan change',          'SALES',   'LOW'),
    ('CANCELLATION_REQUEST', 'Cancellation request', 'SALES',   'MEDIUM')
) AS v (code, name, department_code, default_priority)
JOIN department d ON d.code = v.department_code;
