# ADR-002: Module Communication & Event-Driven Evolution via Redis Streams

- **Status:** Accepted
- **Date:** 2026-12-07
- **Author:** Mohamed Tamer (Phase 2 Architecture & Design Lead) · Reviewed by Mahmoud Hashim & John Sameh

## Context
Section 3.4 requires building a modular monolith first and evolving at least **Notifications** and **Reconciliation** to an event-driven or service-based style running in Docker Compose. Furthermore, Hard Case #5 mandates that an SMS gateway outage (HTTP 503) must **never** fail or roll back a completed payment.

## Options Considered

| Option | Pros | Cons / Risks |
| :--- | :--- | :--- |
| **Option A: `IDomainEventBus` Abstraction -> `RedisStreamEventBus` + Standalone `worker` Container (Chosen)** | Clean Dependency Inversion (`PayBillUseCase` depends only on `IDomainEventBus`); lightweight `redis:7-alpine` (~15 MB RAM) runs reliably in Docker Compose and CI; consumer groups (`XGROUP` / `XREADGROUP` / `XACK`) guarantee at-least-once delivery; `InMemoryEventBus` fallback keeps unit tests fast and deterministic. | Redis Streams offers fewer enterprise routing features than RabbitMQ/Kafka (acceptable for PayLink's domain event volume). |
| **Option B: Direct Synchronous Function Calls Between Modules** | Zero extra infrastructure. | Violates fault isolation (Hard Case #5): slow or failing SMS/Push providers directly block or crash payment responses; cannot independently scale notification workers. |
| **Option C: Apache Kafka Cluster** | High-throughput partitioned streaming. | Requires ZooKeeper/KRaft brokers consuming >1 GB RAM; slow cold start in Docker Compose and CI pipelines; disproportionate operational complexity for PayLink. |

## Decision
1. Keep **synchronous ACID flows** (`PaymentProcessingService -> FraudEvaluationService -> AccountsWalletService`) in-process over explicit service interfaces so balance holds and state transitions commit atomically.
2. Route **post-settlement side effects** (`PaymentCompletedEvent`, `PaymentFailedAndRefundedEvent`) through `IDomainEventBus` implemented by **`RedisStreamEventBus`** (`src/infrastructure/event_bus.py`) publishing strictly after `db.commit()` to Redis stream `paylink:domain_events`, paired with isolated local observer dispatch (`_fallback_bus`) so persisted notification rows appear immediately in synchronous API responses without delaying or rolling back settlement on channel failure.
3. Run the dedicated **`worker` container (`paylink-event-worker`)** (`src/infrastructure/worker.py`) in `docker-compose.yml` consuming `paylink:domain_events` via `XGROUP`/`XREADGROUP`/`XACK`, executing scheduled `+1m/+5m/+15m` `Unknown` re-queries (`run_unknown_requery_cycle`), and providing scheduled NetCo CSV settlement batch export (`run_netco_batch_export_cycle`).

## Consequences
- **Positive:** 100% payment completion even during total SMS gateway failure (`IT-11`, `IT-12`, `IT-13`), plus independent worker scaling in Docker Compose (`docker compose up --scale worker=3`).
- **Trade-off:** Event consumers must be idempotent because Redis Streams delivers events at-least-once (enforced via deterministic `notification_id` and state machine finality guards).
