# PayLink — 8-Minute Demo Video Script & Individual Lab Discussion Guide

**Target Duration:** Exactly **8 minutes** (Deliverable #9 — Phase 2 Student Brief, Page 12).
**Live Stack Startup (2 Commands):**
```bash
cp .env.example .env
docker compose up --build
```
- **Commercial Web Portal:** `http://localhost:3000` (Bilingual EN/AR Nile Ledger UI)
- **OpenAPI 3.1 Swagger Docs:** `http://localhost:8000/docs`
- **Deep Health Check:** `http://localhost:8000/health` (`?include_billers=true` for per-biller status) & `http://localhost:8000/health/billers`
- **Interactive CLI Alternative:** `python scripts/paylink_cli.py --base-url http://localhost:8000`

---

## 1. Scene-by-Scene 8-Minute Demo Video Script

| Time | Presenter | Screen Shown | Exact Live Steps & Talking Points |
| :--- | :--- | :--- | :--- |
| **0:00 – 1:00** | **Mahmoud Hashim** *(Team Lead · Quality, Security & DevOps)* | Terminal + `http://localhost:3000` + `/health` | Run `docker compose up --build` (6 containers: `frontend`, `app`, `worker`, `db`, `redis`, `mock-billers`). Show `GET /health` returning `{"app":"healthy","database":"connected","broker":"redis"}` in `<20ms`. Show Landing Page live `/catalog` JSON-LD billers and toggle `EN ↔ عربي (RTL)` to demonstrate commercial bilingual UI. |
| **1:00 – 3:00** | **John Sameh** *(Phase 2 Requirements & Product Lead)* | `/auth`, `/profile` & `/pay` (`http://localhost:3000`) | Point out that all protected sidebar pages stay hidden while logged out (strict RBAC — zero 1-click staff bypass buttons). Click **Sign In → Register Customer**, enter Full Name, Email, Egyptian mobile (`01x`), and password (**no National ID required**). Open **Profile & Security (`/profile`)** → **Add Card** → click **Meeza (NBE)** preset (`•••• 0011`, PCI-safe token vault storing last 4 only) → click **Pay a bill with your saved card →** (`/pay`). Show **ElectroCo** (`meter_number: 123456789`, `350.00 EGP`) → **Inquire Bill** (`2.50 EGP` server-authoritative fee, total `352.50 EGP`) → **Top Up 352.50 & Pay (•••• 0011)** (recalls saved card automatically without re-typing!). Show `Completed` receipt, click **Replay Same Idempotency-Key** to prove **zero double debit** (Hard Case #1), then open **Transactions → Append-Only Ledger** and the **API Trace Drawer** (`X-Correlation-ID`). |
| **3:00 – 4:45** | **John Sameh** + **Mohamed Tamer** | `/pay` (AquaCo Failure) & `/support` (Forensics Console) | Top up `600.00 EGP` (or use saved card), then click **HC #3: AquaCo Overpay Refusal (Auto-Refund)** preset (`WATER-001`, `500.00 EGP`) → show AquaCo SOAP refusal triggering immediate `SentToBiller → Failed → Refunded` transition and paired `RELEASE_HOLD_DEBIT / RELEASE_HOLD_CREDIT` ledger entries restoring the exact balance (Hard Case #3). Sign out and sign in as **Support Officer** (`support@paylink.eg` / `PayLinkSupport#2026`) → inspect the payment's **Deterministic State Transition Timeline**, paired ledger entries, and SMS/Push delivery outbox (Hard Case #5 fault isolation). |
| **4:45 – 6:15** | **Mohamed Tamer** *(Phase 2 Architecture & Design Lead)* | Admin Command Center (`/admin`) + PR #5 `git diff --stat` | Sign in as **Admin** (`medotemo2000@gmail.com` / `PayLinkAdmin#2026`). Show live **Recharts** daily totals + **Mathematical Ledger Integrity** (`VERIFIED — 0.00 EGP Drift`) + Light/Dark mode toggle. Open **Billers & v1↔v2** (`/admin/billers`) → toggle **ElectroCo** live from `V1` to **`V2 (Signed Piasters)`** → show PR #5 `git diff --stat` in `phase-2/electroco-v2-change-request-report.md` proving **0 lines changed** in all 7 other modules (`biller_integration` containment). Briefly highlight `docs/adr/` (ADR-001..003), `diagrams/`, and Redis Streams `paylink-event-worker`. |
| **6:15 – 8:00** | **Mahmoud Hashim** *(Quality, Security & DevOps Lead)* | GitHub Actions (`8/8 GREEN` on `main`) + Terminal Rollback | Open GitHub Actions showing all **8/8 GREEN** jobs (Lint/Bandit, 82 Unit with **90.03%** domain coverage / **89.85%+** full `src/` coverage, 50 API, 57 Integration/SRS/8 Hard Cases, 50 Postman/Newman E2E + Nginx check, 50 Security/100 TPS Perf, Docker Build, and **Job 8 Local CD Deploy + Deep `/health` check**). Show `phase-2/code-quality-metrics.md` (average CC **`A (2.66)`** across 453 blocks, **0** Grade `D/E/F` blocks after decomposing `pay_bill` from `24 → 11`, **289 total tests**). Show the `<60s` rollback commands (`docker tag paylink-app:prev paylink-app:latest && docker compose up -d --no-build && curl -sf http://localhost:8000/health`). Wrap up with key AI lessons from `phase-2/prompt-log.md`. |

---

## 2. Team Individual Lab Discussion Cheat Sheet (From Dec 19 — 20m Live Coding + 10m Q&A)

Every teammate must attend solo and implement a live 20-minute change with an automated test, then answer 10 minutes of questions on commits & design decisions.

### Live-Coding Extension Recipes (All 3 Possible TA Prompts)

1. **TA asks: "Add a new biller (e.g., `GasCo` / `PetroTrade`) with a test"**
   - **Where to edit (ZERO edits to `payment_processing`, `accounts_wallet`, `fees_commissions`, `fraud_checks`!):**
     1. Create `GasCoAdapter(IBillerInquiryPort, IBillerPaymentPort)` in `src/modules/biller_integration/infrastructure/adapters.py` (or a new file in `infrastructure/`).
     2. Register it via `BillerAdapterFactory.register_adapter("GASCO", ...)` in `src/modules/biller_integration/application/factory.py`.
     3. Seed or create via `POST /api/v1/admin/billers`.
     4. Add unit/integration test following `test_it23_add_new_biller_gasco_zero_core_edits` in `tests/integration/test_integration_hard_cases_50.py` and run `pytest tests/unit/ -v`.

2. **TA asks: "Add a new fee rule (e.g., `Charity 0%` or `Gas 1% capped at 5 EGP`) with a test"**
   - **Where to edit:**
     1. Add a new concrete `IFeeStrategy` subclass in `src/modules/fees_commissions/domain/strategies.py` using strictly `Decimal` + `quantize_egp()` (`ROUND_HALF_UP`, NEVER `float`!).
     2. Wire the category branch into `build_fee_strategy()` in the same file (so `PromotionalZeroFeeDecorator` still wraps it cleanly!).
     3. Write a unit test in `tests/unit/test_ut01_to_ut29_state_and_fees.py` asserting exact `Decimal` output and boundary values, then run `pytest tests/unit/ -v`.

3. **TA asks: "Add a new notification channel (e.g., `EmailNotificationObserver` or `WhatsAppNotificationObserver`) with a test"**
   - **Where to edit:**
     1. Subclass `IDomainEventObserver` in `src/modules/notifications/application/observers.py` (using `RetryNotificationCommand` with 3 retries -> `UNDELIVERED`, isolated inside its own `try/except` so failure never touches payment settlement or SMS/Push).
     2. Subscribe the new observer to `local_bus` in `src/main.py` and `src/infrastructure/worker.py`.
     3. Add a unit test in `tests/unit/test_ut45_to_ut50_adapters_and_observers.py` asserting delivery on `PaymentCompletedEvent` AND fault isolation when the new channel returns HTTP 503.

### Role-Specific Q&A Ownership (10-Minute Oral Defense)
- **Mahmoud Hashim (`20246155`, Team Lead · Phase 2 Quality, Security & DevOps Lead):** Own the 8-job CI/CD pipeline (`.github/workflows/ci-cd.yml`), Ruff/Bandit security baseline, 289-test suite (`tests/unit`, `tests/api`, `tests/integration`, `postman/`, `tests/security_perf`), Argon2id/JWT/RBAC/Anti-IDOR, DB-level immutability triggers (`ST-37`, `ST-38`), connection pooling (`IT-10`, `ST-02`), and `<60s` rollback (`paylink-app:prev`).
- **John Sameh (`20246040`, Phase 2 Requirements & Product Lead):** Own all 40 Gherkin User Stories (`US-01..US-40`), 10 measurable NFRs, 8 resolved domain ambiguities (e.g., FR-27 `refund_requests` vs `Completed` finality, inclusive `<= 200.00 EGP` internet fee, held payments counting toward daily limit), all 8 Hard Cases (`HC #1..#8`), multi-user `(user_id, idempotency_key)` isolation (`ST-33`), and the commercial bilingual UI flows.
- **Mohamed Tamer (`20246094`, Phase 2 Architecture & Design Lead):** Own Clean Architecture 4-layer hexagonal boundaries across 8 modules (`IT-50` AST scan), ADR-001/002/003 trade-offs, all 7 GoF Design Patterns (`State`, `Adapter`, `Factory`, `Strategy`, `Decorator`, `Chain of Responsibility`, `Observer + Command`), Redis Streams `paylink-event-worker` evolution, 17-table `NUMERIC(14,2)` append-only ledger schema, and the ElectroCo API v2 containment proof (`PR #5`, 0 lines changed in all 7 other modules).
