# PayLink — Utility Bill-Payment & Digital Wallet Backend

PayLink is an Egyptian utility bill-payment and digital wallet backend (comparable to Fawry and Vodafone Cash) built with **Clean Architecture (4-Layer Hexagonal Modular Monolith across 8 Modules)**, **SOLID Principles**, **7 GoF Design Patterns**, exact-decimal append-only ledger accounting, **FastAPI**, **PostgreSQL 16**, **Docker Compose**, and **GitHub Actions CI/CD**.

## Team & Role Rotation (Section 7)

| Role | Phase 1 Lead (Due Nov 25) | Phase 2 Lead (Due Dec 18) |
| :--- | :--- | :--- |
| **Requirements & Product Lead** | Mahmoud Hashim (`20246155`, Team Lead) | John Sameh (`20246040`) |
| **Architecture & Design Lead** | John Sameh (`20246040`) | Mohamed Tamer (`20246094`) |
| **Quality, Security & DevOps Lead** | Mohamed Tamer (`20246094`) | Mahmoud Hashim (`20246155`) |

## Architecture & Design Patterns

- **Architectural Styles:** Clean Architecture (Hexagonal 4-Layer Modular Monolith: Presentation, Application, Domain, Infrastructure) + Layered Modularity, evolving Notifications and Reconciliation into Event-Driven Services in Phase 2.
- **7 GoF Design Patterns (+ Repository Port):**
  - **Creational:** `Factory` (`BillerAdapterFactory`)
  - **Structural:** `Adapter` (`ElectroCoAdapter`, `AquaCoSoapAdapter`, `TopUpNetAsyncAdapter`, `NetCoBatchCsvAdapter`), `Decorator` (`PromotionalZeroFeeDecorator`)
  - **Behavioral:** `State` (`IPaymentState` + 8 lifecycle states), `Strategy` (`IFeeStrategy` — Fixed / Percentage+Min / Tiered), `Chain of Responsibility` (`FraudCheckHandler`), `Observer` (`IDomainEventBus` — SMS / Push / Audit), and `Command` (`IRetryCommand`).

## Repository Structure

```text
.
├── .github/workflows/ci-cd.yml            # 8-Job GitHub Actions CI/CD pipeline (250-test blueprint)
├── docs/
│   ├── requirements.md                    # Complete SRS (40 User Stories, 10 NFRs, 28 Endpoints, 8 Ambiguities)
│   ├── prompt-log.md                      # 10 structured AI prompts with honest Rejected/Fixed verdicts
│   ├── devops-foundation.md               # Docker Compose, CI/CD, observability & <60s rollback plan
│   ├── PayLink_CI_CD_and_250_Test_Suite.* # Consolidated CI/CD + 250-test TA review pack (MD + PDF)
│   └── design/                            # 8 verified Mermaid (.mmd) source diagrams + preview & AI fixes
├── Dockerfile                             # Python 3.12-slim FastAPI container definition
├── docker-compose.yml                     # Multi-container stack (app, db, mock-billers)
└── .env.example                           # Environment variables template (no hardcoded secrets)
```

## Quick Start (2 Commands)

```bash
cp .env.example .env
docker compose up --build
```
