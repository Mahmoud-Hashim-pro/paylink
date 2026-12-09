# PayLink — Utility Bill-Payment & Digital Wallet Backend

PayLink is an Egyptian utility bill-payment and digital wallet backend (comparable to Fawry and Vodafone Cash) built with **Clean Architecture (4-Layer Hexagonal Modular Monolith across 8 Bounded Modules)**, **Event-Driven Evolution via Redis Streams**, **SOLID Principles**, **7 GoF Design Patterns**, exact-decimal append-only ledger accounting (`NUMERIC(14,2)`), **FastAPI (OpenAPI 3.1)**, **PostgreSQL 16 + Alembic**, **Docker Compose**, and an **8-Job / 250-Test GitHub Actions CI/CD Pipeline**.

---

## Quick Start (2 Commands — Runs Full Stack Locally)

```bash
cp .env.example .env
docker compose up --build
```

Once healthy (usually `<15s`), explore:
- **Commercial Web Portal (Bilingual EN/AR, Customer / Agent POS / Support / Admin):** `http://localhost:3000`
- **Interactive OpenAPI 3.1 Docs:** `http://localhost:8000/docs`
- **Deep Health Check:** `http://localhost:8000/health` (`?include_billers=true` for per-biller status) & `http://localhost:8000/health/billers`
- **Public SEO JSON-LD Catalog:** `http://localhost:8000/catalog`, `http://localhost:8000/sitemap.xml`, `http://localhost:8000/robots.txt`
- **Interactive Demo CLI:** `python scripts/paylink_cli.py --base-url http://localhost:8000`

> **Default Seeded Demo Accounts (dev/CI only):**
> - Admin: `+201000000001` / `PayLinkAdmin#2026`
> - Support: `+201000000002` / `PayLinkSupport#2026`
> - Retail Agent (`TERM-CAIRO-001`): `+201000000003` / `PayLinkAgent#2026`

---

## Team & Role Rotation (Section 7)

| Role | Phase 1 Lead (Due Nov 25) | Phase 2 Lead (Due Dec 18) |
| :--- | :--- | :--- |
| **Requirements & Product Lead** | Mahmoud Hashim (`20246155`, Team Lead) | John Sameh (`20246040`) |
| **Architecture & Design Lead** | John Sameh (`20246040`) | Mohamed Tamer (`20246094`) |
| **Quality, Security & DevOps Lead** | Mohamed Tamer (`20246094`) | Mahmoud Hashim (`20246155`) |

---

## Architecture, Security & Design Patterns

- **Architectural Styles:** Clean Architecture (4-Layer Hexagonal Modular Monolith across 8 Modules: `accounts_wallet`, `biller_catalog`, `payment_processing`, `biller_integration`, `fees_commissions`, `notifications`, `fraud_checks`, `reconciliation`), evolved with **Redis Streams (`redis:7-alpine`) + dedicated `worker` container** for asynchronous Notifications & Reconciliation.
- **7 GoF Design Patterns:** `State` (8 lifecycle states), `Adapter` (ElectroCo v1/v2, XXE-safe AquaCo SOAP, TopUpNet Async, NetCo CSV), `Factory` (`BillerAdapterFactory`), `Strategy` (`IFeeStrategy`), `Decorator` (`PromotionalZeroFeeDecorator`), `Chain of Responsibility` (`FraudCheckHandler`), and `Observer` + `Command` (`IDomainEventBus`, `RetryNotificationCommand`, `RequeryUnknownPaymentCommand`).
- **Banking-Grade Transaction Security:** Argon2id password hashing, strict HS256 JWT (rejecting `alg=none`), RBAC + Anti-IDOR ownership guards, PostgreSQL `SELECT ... FOR UPDATE` pessimistic locking, DB-level append-only immutability triggers on `ledger_entries` and `audit_logs`, SHA-256 `Idempotency-Key` per user, constant-time HMAC-SHA256 signing (ElectroCo v2 & TopUpNet webhooks with anti-replay timestamps), `defusedxml` XXE defense, CSV formula-injection sanitization, zero `float` monetary types, Ruff + Bandit zero-issue scans.

---

## Running the 250-Test Quality Suite Locally

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt  # Windows: .venv\Scripts\pip install -r requirements.txt
pytest tests/unit/ -v --cov=src/core --cov=src/modules/accounts_wallet/domain --cov=src/modules/fees_commissions/domain --cov=src/modules/fraud_checks/domain --cov=src/modules/notifications/domain --cov=src/modules/payment_processing/domain --cov-fail-under=70
pytest tests/api/ tests/integration/ tests/security_perf/ -v
newman run postman/paylink_e2e_collection.json -e postman/paylink_ci_environment.json
```

---

## Rollback Runbook (`<60s` Recovery)

Every deployment on `main` tags the prior known-good image as `paylink-app:prev` before deploying `paylink-app:latest` and probing `GET /health` for `"database":"connected"`. To roll back manually in `<60s`:

```bash
docker tag paylink-app:prev paylink-app:latest
docker compose up -d --no-build
curl -sf http://localhost:8000/health
```

---

## Repository Structure

```text
.
├── .github/workflows/ci-cd.yml            # 8-Job CI/CD pipeline (250 tests + Docker build + local CD & rollback)
├── alembic/                               # Alembic migrations (17 tables + PostgreSQL append-only triggers)
├── docs/
│   ├── adr/                               # ADR-001 (Style), ADR-002 (Redis Event Broker), ADR-003 (Ledger & Ownership)
│   ├── design/                            # 8 Kroki-verified Mermaid (.mmd) source diagrams
│   ├── requirements.md                    # Complete SRS (40 User Stories, 10 NFRs, 28 Endpoints, 8 Ambiguities)
│   ├── prompt-log.md                      # 18 structured Phase 1 + Phase 2 AI prompts (12 Rejected/Fixed)
│   ├── demo-video-script.md               # 8-minute demo timeline & individual lab live-coding guide
│   ├── design-patterns-catalogue.md       # 7 GoF patterns: problem, before/after, AI critique & folder table
│   ├── architecture-quality-analysis.md   # 1-page Performance, Availability & Modifiability analysis
│   ├── deployment-comparison.md           # 1-page Local Docker vs Cloud VM vs Managed Containers comparison
│   ├── electroco-v2-change-request-report.md # Exact PR #5 git diff --stat containment proof
│   └── devops-foundation.md               # Container topology, observability & branch governance
├── frontend/                              # Commercial FinTech React 19 + TypeScript + Tailwind + Recharts SPA (Nginx container)
├── mock-billers/                          # Standalone FastAPI mock billers (ElectroCo v1/v2, AquaCo SOAP, TopUpNet, SMS/Push)
├── postman/                               # 50-test Postman/Newman E2E collection & CI environment (PT-01..PT-50)
├── scripts/paylink_cli.py                 # Interactive CLI demo client
├── src/                                   # 8 Clean Architecture bounded modules + FastAPI composition root + Redis worker
├── tests/                                 # 206 pytest tests (53 Unit, 50 API, 53 Integration/SRS/Hard Cases, 50 Security/Perf)
├── PayLink_Phase_2_Final_Report.pdf       # Complete 14-page Phase 2 Executive Final Report (<=15 pages)
├── Dockerfile                             # Non-root Python 3.12-slim backend container
├── docker-compose.yml                     # Full 6-container stack (frontend, app, worker, db, redis, mock-billers)
└── .env.example                           # Environment variables template (zero hardcoded secrets)
```
