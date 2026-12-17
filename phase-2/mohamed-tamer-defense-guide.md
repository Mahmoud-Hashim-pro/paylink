# Mohamed Tamer (`20246094`) — Phase 2 Demo, Oral Defense & Live-Coding Guide

> **Roles per Phase 2 Final Report (Section 7):**
> - **Phase 1:** Quality, Security & DevOps Lead (`Dockerfile`, `docker-compose.yml`, `.github/workflows/ci-cd.yml`, `phase-1/devops-foundation.md`)
> - **Phase 2:** Architecture & Design Lead (8-module Clean Architecture, 7 GoF Patterns, 3 ADRs, Redis Streams `worker`, 17-table Alembic schema, ElectroCo v2 containment proof `PR #5`, Quality & Deployment analyses `PR #6`)

---

## 1. Demo Video Script — Mohamed Tamer's Sections

### Segment A (`04:05 – 04:50` in final video) — Support Forensics Console (with John Sameh)
1. **Context:** In `03:15 – 04:05`, John/customer tops up `600.00 EGP` and triggers **HC #3: AquaCo Overpay Refusal (`WATER-001`, `500.00 EGP` against `120.00 EGP` due)** -> `SentToBiller -> Failed -> Refunded` with paired `RELEASE_HOLD_DEBIT / RELEASE_HOLD_CREDIT` ledger entries (`PAY-20261217-EB0F50A3`). *(Note: always stay under the `5,000 EGP` `BASIC` daily limit — using `9,999 EGP` would be blocked earlier by `DailyLimitRule`.)*
2. **Mohamed's Screen:** Switch to **Support Officer** (`support@paylink.eg` / `+201000000002`, password `PayLinkSupport#2026`) at `http://localhost:3000/auth`.
3. **Show & Say:**
   - Open the failed payment's **Deterministic State Transition Timeline** (`Initiated -> FundsHeld -> SentToBiller -> Failed -> Refunded`).
   - Show the **paired append-only ledger entries** restoring the exact available balance (`0.00 EGP` drift).
   - Show the **SMS/Push notification outbox** demonstrating **Hard Case #5 fault isolation** (SMS 503 retries 3 times -> `UNDELIVERED` without affecting payment settlement or Push delivery).

### Segment B (`04:50 – 05:35` in final video) — Admin Command Center & ElectroCo v2 Containment (`PR #5`)
1. **Sign in as Platform Admin** (`medotemo2000@gmail.com` / `+201000000010`, or `+201000000001`, password `PayLinkAdmin#2026`).
2. **Show & Say:**
   - **Recharts Analytics & Mathematical Ledger Integrity:** Point out live daily volume/fees and **`VERIFIED — 0.00 EGP Drift`**.
   - **Billers & `v1 <-> v2` Tab:** Click **Switch API Version -> `V2 (Signed Piasters)`** on **ElectroCo** (zero redeployment, calls `PATCH /api/v1/admin/billers/ELECTROCO`).
   - **Containment Proof (`phase-2/electroco-v2-change-request-report.md`):** Show `PR #5` `git diff --stat`:
     - Only `electroco_v2_adapter.py` (+196), `factory.py` (+8), `config.py` (+1), `docker-compose.yml` (+1), `mock-billers/main.py` (+76), and tests changed.
     - **0 lines changed** in all 7 other bounded modules (`accounts_wallet`, `biller_catalog`, `payment_processing`, `fees_commissions`, `fraud_checks`, `notifications`, `reconciliation`).
   - **ADRs & Redis Streams:** Briefly reference `docs/adr/ADR-001..003` and the standalone `paylink-event-worker` container (`src/infrastructure/worker.py`).

---

## 2. 10-Minute Oral Defense Q&A — Key Talking Points

| Topic Owned | Key Facts & Proof Points to Cite |
| :--- | :--- |
| **8-Module Hexagonal Clean Architecture** | 8 modules under `src/modules/` (`domain/`, `ports/`, `application/`, `infrastructure/`). Every `domain/` package has **0** `fastapi`, `sqlalchemy`, `httpx`, or `redis` imports — enforced automatically by AST scan **`IT-50`** (`tests/integration/test_srs_completeness.py`). |
| **3 ADRs (`docs/adr/`)** | **ADR-001:** Hexagonal Modular Monolith vs 3-Tier vs Day-1 Microservices (single ACID TX for holds + 0 network hops + easy broker extraction). **ADR-002:** `IDomainEventBus -> RedisStreamEventBus` + `worker` vs Direct Calls vs Kafka (~15 MB `redis:7-alpine`, `XGROUP`/`XREADGROUP`/`XACK`, Hard Case #5 isolation). **ADR-003:** Shared Postgres 16 + strict module table ownership + append-only triggers vs mutable `balance` column vs 8 DBs. |
| **7 GoF Design Patterns** | 1. **State** (`states.py`, 8 states, forbids `refund()` on `Unknown`/`Completed`). 2. **Adapter** (`adapters.py`, `electroco_v2_adapter.py`, segregated `IBillerPaymentPort`/`IBillerInquiryPort`/`IBillerSettlementPort`/`IBillerWebhookPort`, `defusedxml` XXE-safe, CSV formula sanitization). 3. **Factory** (`factory.py`, `(code, version)` registry + `get_webhook_adapter`/`get_settlement_adapter` + shared `httpx.Client` pool). 4. **Strategy** (`strategies.py`, `Decimal` + `ROUND_HALF_UP`, `<= 200.00` inclusive). 5. **Decorator** (`FeeDecorator` base, `PromotionalZeroFeeDecorator` wired live in `build_fee_strategy()`, plus reusable `FeeCapDecorator` verified in `test_pattern_enhancements.py`). 6. **Chain of Responsibility** (`rules.py`, `Blocked -> SingleLimit -> DailyLimit -> VelocityWindow`, `98.89%` cov). 7. **Observer + Command** (`src/core/patterns.py` `ICommand`/`CommandInvoker`, `observer_command.py` `94.74%` cov, post-commit publish, isolated `try/except`, `RetryNotificationCommand(3)` & `RequeryUnknownPaymentCommand`). |
| **Event-Driven Evolution (`worker`)** | Post-TX2 commit in `payment_processing`, `PaymentCompletedEvent` & `PaymentFailedAndRefundedEvent` publish to Redis stream `paylink:domain_events`. `paylink-event-worker` (`src/infrastructure/worker.py`) consumes via `XREADGROUP`/`XACK` and runs `+1m/+5m/+15m` `Unknown` requery & NetCo batch export. Independently scalable (`docker compose up --scale worker=3`). |
| **17-Table Append-Only Schema** | `alembic/versions/0001_initial_17_tables_and_immutability.py` + `0002_add_user_email.py` (`users.email` unique nullable column for email-or-phone login). All money columns are `NUMERIC(14,2)`. `BEFORE UPDATE OR DELETE` triggers block mutation on `ledger_entries` & `audit_logs` (`ST-37/38`). |
| **Quality & Deployment Analyses** | `phase-2/architecture-quality-analysis.md` (100-thread `IT-10` race, `ST-01` >=100 TPS, `ST-02` p95 <250ms, `<60s` rollback). `phase-2/deployment-comparison.md` (Local Docker `$0/mo` vs Cloud VM `$35-$65/mo` vs Managed Containers `$90-$220/mo` for CBE/FRA compliance). |

---

## 3. 20-Minute Live Coding Recipes (All 3 Possible TA Tasks)

### Task A: Add a New Utility Biller (e.g. `GasCo` / `PetroTrade`)
1. **Adapter** (`src/modules/biller_integration/infrastructure/adapters.py`):
   Subclass `IBillerInquiryPort` and `IBillerPaymentPort` (from `src/modules/biller_integration/ports/biller_ports.py`). Use `Decimal` / `quantize_egp`, never `float`.
2. **Factory Registration** (`src/modules/biller_integration/application/factory.py:50`):
   Register via `BillerAdapterFactory.register_adapter("GASCO", "v1", builder)` (3 arguments: `biller_code`, `api_version`, `builder`, where `AdapterBuilder = Callable[[str, Decimal, Settings, httpx.Client | None], IBillerPaymentPort]` — see `factory.py:32`).
3. **Onboard**: Via `POST /api/v1/admin/billers` or `src/infrastructure/seed.py`. **Zero edits** in `payment_processing`, `accounts_wallet`, `fees_commissions`, or `fraud_checks`.
4. **Verify**: Mirror `test_it23_add_new_biller_gasco_zero_core_edits` in `tests/integration/test_integration_hard_cases_50.py` and run:
   ```bash
   pytest tests/unit/ tests/integration/test_integration_hard_cases_50.py -k "gasco or factory" -v
   ```

### Task B: Add a New Fee Strategy / Rule (e.g. `Gas 1% capped at 5.00 EGP`)
1. **Compose with existing `FeeCapDecorator`** (`src/modules/fees_commissions/domain/strategies.py`):
   Because `FeeCapDecorator(FeeDecorator)` already exists (and is verified in `tests/unit/test_pattern_enhancements.py`), reuse `PercentageWithMinFeeStrategy` wrapped in `FeeCapDecorator` — or subclass `IFeeStrategy` using `Decimal` and `quantize_egp()` (`ROUND_HALF_UP`) for a brand-new formula:
   ```python
   gas_base = PercentageWithMinFeeStrategy(rate=Decimal("0.01"), min_fee=Decimal("0.00"))
   gas_strategy = FeeCapDecorator(wrapped=gas_base, max_fee=Decimal("5.00"))
   ```
2. **Composer**: Wire the new category branch into `build_fee_strategy()` in `strategies.py` (automatically preserves `PromotionalZeroFeeDecorator` on top of the stack).
3. **Verify**: Add boundary tests (e.g., `100.00 -> 1.00`, `500.00 -> 5.00`, `1000.00 -> 5.00`) in `tests/unit/test_ut01_to_ut29_state_and_fees.py` and run:
   ```bash
   pytest tests/unit/ -v
   ```

### Task C: Add a New Notification Channel (e.g. `WhatsAppNotificationObserver` or enabling `EmailNotificationObserver`)
1. **Observer** (`src/modules/notifications/application/observers.py`):
   *(Note: `EmailNotificationObserver` is already implemented on line 131 as a subclass of `_BaseChannelObserver` and only needs subscribing!)* For a brand-new channel like `WhatsAppNotificationObserver`, subclass `_BaseChannelObserver` (which implements **`IPaymentEventObserver`** from `src/modules/notifications/domain/observer_command.py:63` and wraps `RetryNotificationCommand(max_retries=3)` inside an isolated `try/except` so an HTTP 503 failure marks `UNDELIVERED` and **never** affects payment settlement or SMS/Push).
2. **Subscribe**: Register the new observer on `local_bus` in `src/main.py` (and `src/infrastructure/worker.py` if applicable).
3. **Verify**: Add unit test in `tests/unit/test_ut45_to_ut50_adapters_and_observers.py` testing both happy-path delivery and 503 fault isolation, then run:
   ```bash
   pytest tests/unit/ -v
   ```
