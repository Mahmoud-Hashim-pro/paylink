# ADR-001: Hexagonal Clean Architecture Modular Monolith

- **Status:** Accepted
- **Date:** 2026-12-07
- **Author:** Mohamed Tamer (Phase 2 Architecture & Design Lead) · Reviewed by Mahmoud Hashim & John Sameh

## Context
PayLink processes real-time Egyptian utility bill payments and manages customer digital wallets in EGP. The system must enforce strict financial invariants (no double charges, no negative balances, exact decimal arithmetic), support four heterogeneous biller protocols (REST v1/v2, SOAP/XML, Async Webhooks, Batch CSV), absorb frequent biller API changes (such as ElectroCo v2) without touching core logic, and allow selective extraction of Notifications and Reconciliation into asynchronous event-driven workers in Phase 2.

## Options Considered

| Option | Pros | Cons / Risks |
| :--- | :--- | :--- |
| **Option A: Hexagonal Clean Architecture Modular Monolith (Chosen)** | Strong ACID transactions across wallet holds and payment state transitions; zero network latency between core payment and wallet modules; strict AST-verifiable domain isolation (`domain/` imports 0 framework libraries); trivial to extract `notifications` and `reconciliation` behind `IDomainEventBus`. | Requires team discipline to prevent cross-module shortcut imports (mitigated by automated AST test `IT-50`). |
| **Option B: Classic 3-Tier Layered Monolith** | Simple initial setup. | Business rules leak into FastAPI controllers and SQLAlchemy ORM models; biller protocol changes ripple into payment services; harder to isolate domain unit tests. |
| **Option C: Day-1 Distributed Microservices (8 Separate Services + 8 Databases)** | Independent scaling per service. | Distributed two-phase commit or Saga complexity for wallet holds + payment creation; operational overhead for a 3-person team under a 3-week deadline; higher p95 latency and failure surface. |

## Decision
Adopt a **4-Layer Hexagonal Clean Architecture Modular Monolith** structured into **8 bounded modules** under `src/modules/<module_name>/` (`domain/`, `ports/`, `application/`, `infrastructure/`), enforced automatically by `IT-50` (AST import audit proving zero `fastapi`/`sqlalchemy`/`httpx`/`redis` imports in any `domain/` package).

## Consequences
- **Positive:** Pure domain unit tests (`UT-01..UT-50` + ElectroCo v2 TDD + pattern & DIP tests — `82` tests total) execute in `0.38s` with `90.14%` domain coverage (`933` stmts, CI Run `50303573588`); ElectroCo API v2 was absorbed with **0 lines changed** outside `biller_integration` and configuration (`PR #5`).
- **Trade-off:** Cross-module scalability is initially bounded by vertical scaling of the FastAPI container, mitigated by evolving `notifications` and `reconciliation` onto Redis Streams workers (ADR-002).
