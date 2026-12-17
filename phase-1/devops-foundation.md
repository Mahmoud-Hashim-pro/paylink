# PayLink DevOps Foundation, Security & Observability Specification
## Phase 1 Infrastructure, CI/CD Architecture & Governance Plan

---

## 1. Overview & Container Topology

The PayLink Phase 1 DevOps blueprint defines a containerized, reproducible multi-service environment so any teammate or grader can clone the repository, run `docker compose up`, and verify the Clean Architecture FastAPI backend, PostgreSQL 16 relational engine (17 normalized tables), and isolated Mock Billers over a private bridge network.

```mermaid
flowchart LR
    subgraph Network["Isolated Docker Bridge Network (paylink-net)"]
        App["PayLink API Container\nPython 3.12-slim / FastAPI\nPort 8000 (/docs, /health, /catalog)"]
        DB[("PostgreSQL 16 Alpine\nPort 5432\n17 Tables, NUMERIC(14,2)\nHealthcheck: pg_isready")]
        Mocks["Mock Billers Container\nPort 8001\nElectroCo REST (v1/v2)\nAquaCo SOAP/XML\nTopUpNet Async Webhook"]
    end

    App -- "SQLAlchemy 2.0 / ACID\nSELECT FOR UPDATE" --> DB
    App -- "10s Timeout / HMAC-SHA256\nX-Correlation-ID" --> Mocks
    Mocks -- "Async Webhook Callback\nPOST /api/v1/callbacks/topupnet" --> App
```

---

## 2. Containerized Services Specification (`docker-compose.yml` Blueprint)

1. **`app` (PayLink Core Backend — Clean Architecture Modular Monolith)**:
   - **Base Image**: `python:3.12-slim` (non-root container user for security)
   - **Port**: `8000:8000`
   - **Key Endpoints**:
     - `GET /health` — Deep health check verifying application readiness, database connectivity, and migration version.
     - `GET /docs` & `GET /openapi.json` — OpenAPI 3.1 interactive Swagger documentation with SEO metadata.
     - `GET /catalog`, `GET /sitemap.xml`, `GET /robots.txt` — Public semantic biller catalog with `schema.org/PaymentService` JSON-LD metadata; transactional routes enforce `X-Robots-Tag: noindex, nofollow`.
   - **Startup Guard**: `depends_on` `db` with `condition: service_healthy`.
2. **`db` (PostgreSQL 16 Relational Engine)**:
   - **Image**: `postgres:16-alpine`
   - **Port**: `5432:5432`
   - **Healthcheck**: `pg_isready -U ${POSTGRES_USER:-paylink_user} -d ${POSTGRES_DB:-paylink_db}` (interval 5s, timeout 5s, retries 5).
   - **Persistence**: Named Docker volume `postgres_data`; schema versioned via Alembic migrations covering all **17 tables** in `design/er_diagram.mmd`.
3. **`mock-billers` (External Utility Simulation Service)**:
   - **Port**: `8001:8001`
   - **Capabilities**: Simulates ElectroCo (REST/JSON v1 + Phase 2 signed piaster v2), AquaCo (SOAP/XML with 2–4s latency and overpayment faults), TopUpNet (async `"accepted"` + delayed webhook callback), plus fault-injection toggles for 12s timeouts and provider outages.

---

## 3. End-to-End Security, Monitoring & Observability Controls

- **Transport & Auth Security**: TLS 1.3 at edge proxy, Argon2id password hashing, JWT authentication with strict RBAC guards (`CUSTOMER`, `AGENT`, `SUPPORT`, `ADMIN`), HMAC-SHA256 request signatures for ElectroCo v2, and zero hardcoded secrets (injected via environment variables).
- **Transaction Monitoring & Traceability**:
  - Every request receives an `X-Correlation-ID` propagated across structured JSON logs, `ledger_entries`, `payment_state_transitions`, biller HTTP headers, and `audit_logs`.
  - Automated CI invariant assertions verify `0` double charges, `0` negative balances, `100%` ledger-to-audit coverage, and exact `Decimal` (`NUMERIC(14,2)`) rounding.

---

## 4. GitHub Actions CI/CD Pipeline Architecture (`.github/workflows/ci-cd.yml`)

Triggered on every `push` to `main`/`develop`, every version/phase tag (`phase-*`, `v*`, `final`), every `pull_request` targeting `main`, and manual `workflow_dispatch`:

| Stage / Job | Tools & Checks | Quality Gate |
| :--- | :--- | :--- |
| **1. `lint-and-security`** | Mermaid `.mmd` check + `ruff check .` + `ruff format --check .` + `bandit -r src/` + zero-float monetary regex guard | Zero lint, formatting, or security-rule violations; zero floating-point money usage. |
| **2. `unit-tests`** | `pytest tests/unit/ --cov=src --cov-fail-under=70` (50 unit tests) | 100% passing domain/FSM/GoF pattern tests and **>= 70% line coverage** on domain logic (NFR-6). |
| **3. `api-tests`** | `pytest tests/api/` against live `postgres:16-alpine` service container (50 API/RBAC/SEO tests) | 100% passing API contract, Pydantic Decimal, JWT/RBAC, and OpenAPI/SEO checks. |
| **4. `integration-tests`** | `pytest tests/integration/` against live `postgres:16-alpine` (50 integration & 8 Hard-Cases tests) | 100% passing concurrency locks, idempotency, timeout/reconciliation, and ledger invariants. |
| **5. `postman-newman-tests`** | Node.js 20 + Newman CLI running `postman/paylink_e2e_collection.json` (50 E2E tests) | Full end-to-end HTTP collection passes cleanly. |
| **6. `security-and-performance-tests`** | Pytest + Locust security, 100 TPS load & compliance invariants (50 tests) | Zero double charges, zero negative balances, compliance invariants verified. |
| **7. `docker-build`** | `docker compose config -q` + `docker build -t paylink-app:${GITHUB_SHA} .` | Container topology and images build cleanly from a fresh repository checkout. |
| **8. `deploy-local`** | Local CD deployment on `main` push (supports self-hosted runner via `vars.USE_SELF_HOSTED_RUNNER=true`), deep `/health` check & `<60s` rollback to `paylink-app:prev` | Deployment passes `/health` (`"database":"connected"`) or automatically rolls back in under 60 seconds. |

---

## 5. Protected Branch & Pull Request Governance Policy

1. **Protected `main` Branch**: Direct commits and force-pushes to `main` are blocked; all work flows through feature branches (`feat/*`, `docs/*`, `fix/*`) and pull requests.
2. **Mandatory CI Checks**: All required CI pipeline stages in `.github/workflows/ci-cd.yml` must pass before merge.
3. **Mandatory Peer Review**: At least one teammate must review and approve every pull request.
4. **AI Contribution Disclosure (Section 5)**: Any commit where AI generated more than 50% of the change must name the AI tool in the commit message and be logged with an honest verdict in `phase-2/prompt-log.md`.
5. **Phase Submission Tagging**: All Phase 1 deliverables are frozen and tagged as `phase-1` (`git tag -a phase-1`).
