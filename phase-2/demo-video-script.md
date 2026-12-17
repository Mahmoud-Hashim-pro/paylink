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

## 1. Scene-by-Scene 8-Minute Demo Video Map (`Paylink Phase2 Demo 8Min.mp4` — `08:00`, `PR #17`)

> Matches the exact 12-scene live narrated recording (`1280×720`, `25 fps`, H.264 + AAC, `22.1 MB`) at [`phase-2/Paylink Phase2 Demo 8Min.mp4`](./Paylink%20Phase2%20Demo%208Min.mp4). *(Note: GitHub Actions Linux CI reports **90.14%** domain coverage on 82 unit tests; local Windows reports **90.03%** — both well above the `>= 70%` gate.)*

| Time | Section / Owner | Screen Shown | Verified Live Steps & Outcome |
| :--- | :--- | :--- | :--- |
| **00:00 – 00:25** | **Intro & Roadmap** *(All)* | Title Card | Team roster (`Mahmoud Hashim`, `Mohamed Tamer`, `John Sameh`), all 3 Brief #9 deliverables, and verified metrics strip (`289` tests, `90.14%` CI cov, `A (2.66)` CC, `8/8` jobs). |
| **00:25 – 01:05** | **System Boot & Portal** *(Mahmoud Hashim)* | Terminal + `/docs` + `/` | Verbatim `docker compose ps` (`6/6 healthy`), `GET /health?include_billers=true`, OpenAPI 3.1 Swagger (`45` endpoints), Landing Page (hidden protected sidebar, 8-state FSM incl. `Rejected`, live `/catalog`), and `EN ↔ عربي (RTL)` toggle. |
| **01:05 – 01:45** | **Auth & Card Vault** *(John Sameh)* | `/auth`, `/dashboard`, `/profile` | Strict RBAC (zero 1-click staff bypasses). Register `Sara Mansour` with name, email & Egyptian mobile (**no National ID**). Personalized greeting, `0.00 EGP` balance (`BASIC` 5k tier). Link PCI-safe **Meeza (NBE)** preset (`•••• 0011`, last 4 only). |
| **01:45 – 02:40** | **★ Brief #1: Pay a Bill** *(John Sameh)* | `/pay` | Select **ElectroCo Paid (350)** (`123456789`, `350.00 EGP`) → **Inquire Bill** (`+2.50 EGP` server fee = `352.50 EGP`). Saved `MEEZA •••• 0011` recalled automatically → **Top Up 352.50 & Pay** → **`Completed`** (`PAY-20261217-411359EF` / `ELEC-B89C0F66`). Click **Replay Same Idempotency-Key** → **`Idempotent Replay Verified`** (HC #1, zero double debit). |
| **02:40 – 03:15** | **Ledger & Alerts** *(John Sameh)* | `/transactions`, `/dashboard`, `/notifications` | Inspect `Append-Only Ledger` (`TOPUP +352.50`, `HOLD_DEBIT -352.50`, `HOLD_CREDIT +352.50`, `CAPTURE_HOLD -352.50`), updated Dashboard (`Completed Bills: 1`, `350.00 / 5,000.00` quota), and async SMS/Push alerts + `EMAIL` extension-point note. |
| **03:15 – 04:05** | **★ Brief #2: Failed → Refunded** *(John Sameh)* | `/cards`, `/pay`, `/transactions` | Top up **`600.00 EGP`** → select **HC #3: AquaCo Overpay Refusal** (`WATER-001`, `500.00 EGP` vs `120.00 EGP` due) → pay from wallet → SOAP fault triggers **`SentToBiller → Failed → Refunded`** (`PAY-20261217-EB0F50A3`). Ledger confirms paired `RELEASE_HOLD_DEBIT / RELEASE_HOLD_CREDIT` restoring `600.00 EGP` (`0.00` drift). |
| **04:05 – 04:50** | **Support Forensics** *(Mohamed Tamer)* | `/auth`, `/support`, `/support/accounts` | Sign in as `support@paylink.eg` (`PayLinkSupport#2026`). Inspect `PAY-20261217-EB0F50A3` **Deterministic State Timeline** (`Failed → Refunded`), Push/SMS refusal alerts, `PAY-20261217-411359EF`, and `Accounts & KYC`. |
| **04:50 – 05:35** | **Admin & `v1 → v2`** *(Mohamed Tamer)* | `/auth`, `/admin`, `/admin/billers` | Sign in as Admin (`modihashim2006@gmail.com` / `PayLinkAdmin#2026`). Show live Recharts KPIs, click **Run Integrity Check** (`VERIFIED — 0.00 EGP Drift`), toggle **Dark Mode**, and flip **ElectroCo** live from **`V1` → `V2 (Signed Piasters)`**. |
| **05:35 – 06:10** | **Matrix & Audit Logs** *(Mohamed Tamer)* | `/use-cases`, `/admin/audit` | Open **`40 User Stories Matrix (US-01..US-40)`** tab and inspect trigger-protected append-only `audit_logs`. |
| **06:10 – 06:55** | **★ Brief #3: CI/CD (`8/8`)** *(Mahmoud Hashim)* | GitHub CLI / API Output | Verbatim **Run `#50103395734`** (`main @ 97857d0`, `8/8 GREEN`, `7m 27s`), Job 2 (`82 passed`, **`90.14%`** cov), Job 5 Newman (`50/50`, `0` failed), and PR #5 containment proof (`0` lines changed in all 7 other modules). |
| **06:55 – 07:40** | **★ Brief #3: CD & Rollback** *(Mahmoud Hashim)* | Job 8 Log + Local Terminal | Verbatim Job 8 `deploy-local` log (`6` containers `Healthy` → `Deployment healthy!`) + live local `paylink-app:prev` (`681 MB`) tag, `docker compose up -d --no-build`, `<60s` rollback command, and `GET /health`. |
| **07:40 – 08:00** | **Closing Summary** *(All)* | Closing Card | All 3 Brief #9 deliverables checked green · `289` tests · `90.14%` CI cov · `0.00 EGP` drift · `14`-page report · `20` prompt-log entries · `tag: final`. |

---

## 2. Team Individual Lab Discussion Cheat Sheet (From Dec 19 — 20m Live Coding + 10m Q&A)

Every teammate must attend solo and implement a live 20-minute change with an automated test, then answer 10 minutes of questions on commits & design decisions.

### Live-Coding Extension Recipes (All 3 Possible TA Prompts)

1. **TA asks: "Add a new biller (e.g., `GasCo` / `PetroTrade`) with a test"**
   - **Where to edit (ZERO edits to `payment_processing`, `accounts_wallet`, `fees_commissions`, `fraud_checks`!):**
     1. Create `GasCoAdapter(IBillerInquiryPort, IBillerPaymentPort)` in `src/modules/biller_integration/infrastructure/adapters.py` (or a new file in `infrastructure/`).
     2. Register it via `BillerAdapterFactory.register_adapter("GASCO", "v1", builder)` (3 arguments: `biller_code`, `api_version`, `builder`) in `src/modules/biller_integration/application/factory.py:50`.
     3. Seed or create via `POST /api/v1/admin/billers`.
     4. Add unit/integration test following `test_it23_add_new_biller_gasco_zero_core_edits` in `tests/integration/test_integration_hard_cases_50.py` and run `pytest tests/unit/ -v`.

2. **TA asks: "Add a new fee rule (e.g., `Charity 0%` or `Gas 1% capped at 5 EGP`) with a test"**
   - **Where to edit:**
     1. Reuse `FeeCapDecorator` (already in `src/modules/fees_commissions/domain/strategies.py:85`) to wrap `PercentageWithMinFeeStrategy`, or add a new concrete `IFeeStrategy` subclass using strictly `Decimal` + `quantize_egp()` (`ROUND_HALF_UP`, NEVER `float`!).
     2. Wire the category branch into `build_fee_strategy()` in the same file (so `PromotionalZeroFeeDecorator` still wraps it cleanly!).
     3. Write a unit test in `tests/unit/test_ut01_to_ut29_state_and_fees.py` asserting exact `Decimal` output and boundary values, then run `pytest tests/unit/ -v`.

3. **TA asks: "Add a new notification channel (e.g., `WhatsAppNotificationObserver`, or enable `EmailNotificationObserver`) with a test"**
   - **Where to edit:**
     1. *(Note: `EmailNotificationObserver` already exists in `src/modules/notifications/application/observers.py:131` and only needs subscribing!)* For a brand-new channel, subclass `_BaseChannelObserver` in `observers.py` (which implements **`IPaymentEventObserver`** from `src/modules/notifications/domain/observer_command.py:63` and wraps `RetryNotificationCommand` with 3 retries -> `UNDELIVERED` inside an isolated `try/except` so failure never touches payment settlement or SMS/Push).
     2. Subscribe the new observer to `local_bus` in `src/main.py` and `src/infrastructure/worker.py`.
     3. Add a unit test in `tests/unit/test_ut45_to_ut50_adapters_and_observers.py` asserting delivery on `PaymentCompletedEvent` AND fault isolation when the new channel returns HTTP 503.

### Role-Specific Q&A Ownership (10-Minute Oral Defense)
- **Mahmoud Hashim (`20246155`, Team Lead · Phase 2 Quality, Security & DevOps Lead):** Own the 8-job CI/CD pipeline (`.github/workflows/ci-cd.yml`), Ruff/Bandit security baseline, 289-test suite (`tests/unit`, `tests/api`, `tests/integration`, `postman/`, `tests/security_perf`), Argon2id/JWT/RBAC/Anti-IDOR, DB-level immutability triggers (`ST-37`, `ST-38`), connection pooling (`IT-10`, `ST-02`), and `<60s` rollback (`paylink-app:prev`).
- **John Sameh (`20246040`, Phase 2 Requirements & Product Lead):** Own all 40 Gherkin User Stories (`US-01..US-40`), 10 measurable NFRs, 8 resolved domain ambiguities (e.g., FR-27 `refund_requests` vs `Completed` finality, inclusive `<= 200.00 EGP` internet fee, held payments counting toward daily limit), all 8 Hard Cases (`HC #1..#8`), multi-user `(user_id, idempotency_key)` isolation (`ST-33`), and the commercial bilingual UI flows.
- **Mohamed Tamer (`20246094`, Phase 2 Architecture & Design Lead):** Own Clean Architecture 4-layer hexagonal boundaries across 8 modules (`IT-50` AST scan), ADR-001/002/003 trade-offs, all 7 GoF Design Patterns (`State`, `Adapter`, `Factory`, `Strategy`, `Decorator`, `Chain of Responsibility`, `Observer + Command`), Redis Streams `paylink-event-worker` evolution, 17-table `NUMERIC(14,2)` append-only ledger schema, and the ElectroCo API v2 containment proof (`PR #5`, 0 lines changed in all 7 other modules).
