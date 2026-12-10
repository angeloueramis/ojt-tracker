# ERD (3NF) — OJT Tracker

```mermaid
erDiagram
    USER ||--o| PLACEMENT : "student has one"
    USER ||--o{ PLACEMENT : "advisor supervises many"
    COMPANY ||--o{ PLACEMENT : hosts
    PLACEMENT ||--o{ TIMELOG : has
    PLACEMENT ||--o{ REPORT : has
    USER ||--o{ AUDITLOG : triggers

    USER { bigint id PK
           varchar username UK
           varchar password "PBKDF2-SHA256 hash"
           varchar role "student | advisor"
           varchar student_number UK }
    COMPANY { bigint id PK
              varchar name UK
              varchar address }
    PLACEMENT { bigint id PK
                bigint student_id FK,UK
                bigint advisor_id FK
                bigint company_id FK
                int required_hours
                date start_date
                date end_date }
    TIMELOG { bigint id PK
              bigint placement_id FK
              datetime clock_in
              datetime clock_out "nullable = open session"
              text tasks
              varchar status "pending|approved|rejected"
              bigint reviewed_by_id FK
              datetime reviewed_at
              varchar remarks }
    REPORT { bigint id PK
             bigint placement_id FK
             smallint week_number
             varchar stored_path
             varchar original_name
             int size_bytes
             smallint grade "0-100 nullable"
             varchar feedback
             bigint graded_by_id FK }
    AUDITLOG { bigint id PK
               bigint user_id FK
               inet ip_address
               varchar method
               varchar path
               varchar action
               smallint status_code
               datetime created_at }
```

## Why it is in 3NF (defense talking points)
* **1NF** – every column is atomic; no repeating groups.
* **2NF** – every table has a single-column surrogate key, so no partial dependencies.
* **3NF** – no transitive dependencies: company details live only in `COMPANY`; **hours are never stored** (derived from `clock_in`/`clock_out` with ORM `Sum`), so nothing can drift out of sync.
* **DB-level integrity**: `UNIQUE(placement) WHERE clock_out IS NULL` (one open session), `CHECK(clock_out > clock_in)`, `UNIQUE(placement, week_number)`, `CHECK(grade <= 100)`, FK `ON DELETE` rules, and indexes on `(placement, status)`, `clock_in`, `role`, `created_at`.
