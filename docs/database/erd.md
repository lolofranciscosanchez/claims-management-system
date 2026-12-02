# Entity-Relationship Diagram 

> Logical model, implemented in the Flyway migration [`V1__create_schema.sql`](../../src/main/resources/db/migration/V1__create_schema.sql). Timestamps are stored as `TIMESTAMPTZ` (UTC).

```mermaid
erDiagram
    CUSTOMER ||--o{ CUSTOMER_SERVICE : "has"
    SERVICE_TYPE ||--o{ CUSTOMER_SERVICE : "is of type"
    CUSTOMER ||--o{ CLAIM : "opens"
    CUSTOMER_SERVICE ||--o{ CLAIM : "affected by"
    CLAIM_CATEGORY ||--o{ CLAIM : "classifies"
    DEPARTMENT ||--o{ CLAIM_CATEGORY : "is responsible for"
    DEPARTMENT ||--o{ EMPLOYEE : "employs"
    EMPLOYEE |o--o{ CLAIM : "is assigned"
    CLAIM ||--o{ CLAIM_STATUS_HISTORY : "records"
    CLAIM ||--o{ CLAIM_COMMENT : "has"
    STATUS ||--o{ CLAIM_STATUS_HISTORY : "is used in"

    CUSTOMER {
        bigint id PK
        varchar document_number UK
        varchar full_name
        varchar email
        varchar phone
        timestamp created_at
    }
    
    SERVICE_TYPE {
        int id PK
        varchar name "MOBILE, INTERNET, TV, LANDLINE"
    }
    CUSTOMER_SERVICE {
        bigint id PK
        bigint customer_id FK
        int service_type_id FK
        varchar line_or_account_number UK
        varchar status "ACTIVE, SUSPENDED, CANCELLED"
        date start_date
    }
    DEPARTMENT {
        int id PK
        varchar code UK "TECH, BILLING, SALES"
        varchar name
    }
    CLAIM_CATEGORY {
        int id PK
        varchar code UK
        varchar name
        int department_id FK
        varchar default_priority
    }
    EMPLOYEE {
        bigint id PK
        varchar full_name
        varchar email UK
        varchar role "AGENT, SUPERVISOR"
        int department_id FK
        boolean active
    }
    CLAIM {
        bigint id PK
        varchar claim_number UK
        bigint customer_id FK
        bigint customer_service_id FK
        int category_id FK
        bigint assigned_employee_id FK "nullable"
        text description
        varchar priority "LOW, MEDIUM, HIGH, CRITICAL"
        timestamp sla_due_at
        smallint rating "nullable, 1-5"
    }
    CLAIM_STATUS_HISTORY {
        bigint id PK
        bigint claim_id FK
        int status_id FK
        timestamp started_at
        timestamp ended_at "nullable, null = current status"
        varchar changed_by
        varchar note
    }
    STATUS {
        int id PK
        varchar name
        varchar code "OPEN, ASSIGNED, REJECTED, IN_PROGRESS, RESOLVED, PENDING_CUSTOMER, CLOSED"
        text description
    }
    CLAIM_COMMENT {
        bigint id PK
        bigint claim_id FK
        varchar author_type "CUSTOMER, EMPLOYEE"
        varchar author_name
        text body
        timestamp created_at
    }
```

## Design decisions 

| Decision | Reason |
|---|---|
| Claim status history with validity periods (started_at / ended_at) and a STATUS lookup table | No redundancy: the status lives in one place. Time spent in each status is calculated directly. Alternative considered: storing the current status in CLAIM (faster reads, but duplicated data). Trade-off accepted: getting the current status requires a join with the open history record. |
| Claim dates (created_at, resolved_at, closed_at) not stored in CLAIM | They are derived from the status history, so storing them would duplicate data. |
| `sla_due_at` stored, not calculated on each query | Depends on holidays from an external API; storing it makes reports simple and fast. |
| Priority stored in CLAIM, not in STATUS | Priority is a property of each claim and can be changed by a supervisor; two claims in the same status can have different priorities.|
| Catalog relations are 0..N (e.g. DEPARTMENT \|\|--o{ EMPLOYEE) | Mandatory membership is enforced by the NOT NULL FK on the child side; a parent (new department, category or service type) can exist before its first child. |
| assigned_employee_id nullable (EMPLOYEE \|o--o{ CLAIM) | A new claim (OPEN) has no agent until a supervisor assigns one. |
| BR-07 ownership enforced by a composite FK: `claim(customer_service_id, customer_id)` → `customer_service(id, customer_id)` | The database itself rejects a claim on another customer's service. The "not CANCELLED" half of BR-07 depends on the service status when the claim is opened (a service may be cancelled later), so it is checked in the service layer. |
| BR-06 (no gaps or overlaps between periods) enforced in the service layer | A database guarantee would need an exclusion constraint (`btree_gist` extension); the service closes the previous period and opens the next one with the same timestamp, in one transaction. |
| The 7 STATUS rows are inserted by V1, not by the seed data (V2) | They are reference data the state machine depends on, not demo data. |
| Integration tests run on PostgreSQL (Testcontainers), not H2 | H2 does not support partial indexes, so it cannot run V1. Testing on the production database engine costs a few seconds per run and requires Docker. |
| Catalogs (service types, departments, claim categories) are reference data in `db/migration` (V2) | Every environment needs them, production included, and the API only reads them (CMS-114). |
| Demo data in a separate Flyway location, `db/seed`, loaded only with the `dev` profile | Fictional customers and claims must never reach production. Trade-off: the file still ships inside the jar, so the protection is the profile, not the build; and the demo data is not tested by a production start-up (`SeedDataTest` covers it instead). |
| Demo data as a repeatable migration (`R__demo_data.sql`) instead of a versioned one | Flyway runs `R__` files after all versioned migrations, so future schema versions (V3, V4...) never clash with the seed's version number. It runs again whenever the file changes, so it starts by emptying the demo tables (`TRUNCATE ... RESTART IDENTITY`): data created by hand in a dev database is lost when the seed changes. |
| Demo data generated by a script (`database/seed/generate_demo_data.py`) with a fixed random seed and fixed dates | 300 claims with their history cannot be written by hand. The fixed seed makes every run produce the same file, so query results are reproducible. |
| BR-07 "not CANCELLED" is checked in the demo data by never using CANCELLED services | The schema only stores the current service status, not when it was cancelled, so a claim opened before a cancellation cannot be told apart from an invalid one. |

## Suggested indexes and constraints
- Unique partial index `claim_status_history(claim_id) WHERE ended_at IS NULL` → only one current status per claim.
- `CHECK (ended_at IS NULL OR ended_at > started_at)` → valid periods.
- Index `claim_status_history(status_id) WHERE ended_at IS NULL` → "claims currently in status X" (workload, open claims).
- Index `claim(sla_due_at)` → SLA breach report.
- Index `claim(customer_id)` → customer history.
- Index `claim(assigned_employee_id)` → an agent's workload ("my claims").
- Index `claim_comment(claim_id)` → comments of one claim.
- Index `claim_status_history(claim_id, started_at)` → chronological timeline of a claim (FR-08) and resolution-time reports.
- Named `CHECK` constraints for every fixed value set (priority, role, service status, author type) and `rating BETWEEN 1 AND 5`.
