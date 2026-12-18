# PayLink Architecture Quality Analysis (Performance, Availability & Modifiability)

**Architecture:** Clean Architecture 4-Layer Hexagonal Modular Monolith (8 Modules) + Event-Driven Redis Streams Workers (`frontend`, `app`, `worker`, `db`, `redis`, `mock-billers`).

---

## 1. Performance Analysis (Target: >= 100 TPS, p95 < 250 ms, 0% Unhandled 5xx)

| Bottleneck / Risk | Architectural Mitigation Implemented | Measured Verification |
| :--- | :--- | :--- |
| **External HTTP Socket Exhaustion** | Shared connection-pooled `httpx.Client(max_connections=100, max_keepalive_connections=50)` in `src/main.py` lifespan eliminates TCP handshake & `TIME_WAIT` churn per biller/SMS call. | `ST-02` p95 latency well below `<250ms`; `ST-04` `/health < 50ms`. |
| **Database Lock Contention** | Two-phase transaction design: **TX 1** acquires `SELECT ... FOR UPDATE` on `wallets` ONLY for fraud check + hold insertion (`~3ms`) and commits **before** calling slow external billers (e.g., 2–4s AquaCo SOAP or 12s ElectroCo timeout). **TX 2** re-acquires the lock only for final capture/release. | `IT-10` 100-thread race resolves deterministically with **1 success, 99 clean rejections, 0 deadlocks, 0 negative balances**. |
| **Ledger Aggregation Speed** | Composite B-Tree index `ix_ledger_wallet_bucket_created (wallet_id, ledger_bucket, created_at)` and `ix_payments_customer_created` accelerate balance sums and 60s velocity queries. | `ST-01` sustained >100 ops/sec with 0% unhandled 5xx; `ST-31` velocity rejection `<200ms`. |
| **Public Read Caching** | `/catalog` serves `ETag` (`304 Not Modified`), `Cache-Control: public, max-age=300`, and `GZipMiddleware`. | `ST-05` `<100ms` with `304 Not Modified`. |

---

## 2. Availability & Fault Tolerance Analysis (Target: Per-Biller Isolation, <60s Rollback)

| Failure Mode | System Behavior & Recovery Mechanism | Measured Verification |
| :--- | :--- | :--- |
| **Live Biller Timeout (>10s, HC #2)** | Strict `live_biller_timeout_sec` (`10.0s`) aborts hung socket, transitions `SentToBiller -> Unknown`, keeps funds **safely held** (never auto-refunds), returns HTTP `202 Accepted`, and resolves via 3 retries (`+1m/+5m/+15m`) or nightly reconciliation CSV. | `IT-03`, `IT-04`, `IT-05`, `IT-06`, `IT-18`, `IT-19`, `PT-27`, `ST-42`. |
| **Single Biller Outage (NFR-3)** | Per-biller adapters and non-blocking external calls ensure a 100% outage on AquaCo or a 12s hang on ElectroCo causes **0% degradation** on healthy billers. `/health/billers` reports per-biller health independently. | `IT-25`, `IT-26`, `AT-48`. |
| **SMS / Push Gateway Outage (HC #5)** | Domain events publish **after** TX 2 commits via `IDomainEventBus` (`RedisStreamEventBus` + `InMemoryEventBus` isolation). `RetryNotificationCommand` retries 3 times then marks `UNDELIVERED` without touching payment settlement or independent channels. | `IT-11`, `IT-12`, `IT-13`, `UT-50`. |
| **Bad Production Release** | GitHub Actions Job 8 tags `paylink-app:latest -> paylink-app:prev` before deploying, probes `GET /health` for `"database":"connected"`, and automatically rolls back to `paylink-app:prev` in `<60s` on failure. | Verified **8/8 GREEN** on `main` (Run `50303573588`, `289` tests, `90.14%` domain coverage), `ST-49`. |

---

## 3. Modifiability Analysis (Target: 0 Lines Changed Outside `biller_integration` + Config)

| Evolution Scenario | Why the Architecture Absorbs It Cleanly | Empirical Proof in Repo |
| :--- | :--- | :--- |
| **ElectroCo API v2 Change Request (Renamed JSON keys, integer piasters, HMAC-SHA256)** | Isolated behind `IBillerPaymentPort` / `IBillerInquiryPort` and resolved by `BillerAdapterFactory` via `billers.active_api_version`. | **PR #5 `git diff --stat`**: ONLY `electroco_v2_adapter.py`, `factory.py`, `config.py`, `docker-compose.yml`, `mock-billers/main.py`, and tests modified — **0 lines changed** in all 7 other modules (`IT-24`). |
| **Onboarding a New Biller (HC #8 — `GasCo`)** | `BillerAdapterFactory.register_adapter(...)` + `POST /api/v1/admin/billers` enables new providers with zero core code changes. | `IT-23` passes end-to-end with 0 core edits. |
| **Runtime Fee / Limit / Promo Changes (FR-24)** | `IFeeStrategy` + `PromotionalZeroFeeDecorator` and `FraudCheckHandler` load live values from `system_configurations` on every call — zero redeploy needed. | `AT-42`, `IT-38`, `IT-39`, `PT-42`. |
| **Clean Architecture Boundary Enforcement** | Pure Python `domain/` packages have zero framework dependencies, enabling painless database or web framework swaps. | `IT-50` AST scan passes 100%. |
