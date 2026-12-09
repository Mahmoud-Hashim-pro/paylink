# PayLink — Software Requirements Specification (SRS)
## Phase 1: Complete Requirements Pack, 40 User Stories, 10 NFRs, API Contract & Traceability Matrix

**Project:** PayLink Utility Bill-Payment & Digital Wallet Backend  
**Course:** FCAI — Software Design & Architecture (Phase 1 — 30 Points, Due Wednesday 25 November 2026)  
**Declared Stack:** Python 3.12 · FastAPI · SQLAlchemy 2.0 · Alembic · PostgreSQL 16 · Pydantic v2 · Pytest · Ruff · Docker Compose · GitHub Actions  
**Architecture Style:** Clean Architecture — 4-Layer Hexagonal Modular Monolith (8 Modules), evolving Notifications and Reconciliation into Event-Driven Services via a Broker in Phase 2  
**Design Principles:** SOLID · Clean Code · Clean Architecture · 7 GoF Design Patterns · End-to-End Security & Transaction Monitoring · SEO / Semantic OpenAPI 3.1  

---

## 1. Executive Summary & Problem Formulation (In Our Own Words)

### 1.1 The Egyptian Utility Bill-Payment Landscape
In Egypt, millions of citizens settle monthly utility and telecom obligations (electricity, water, mobile top-up, and home internet). Paying bills manually at physical utility branches involves long queues, operational bottlenecks, and cash-handling errors. Platforms such as Fawry, Aman, and Vodafone Cash revolutionized this experience by offering instant electronic bill settlement through mobile wallets and neighborhood retail shops.

**PayLink** is a mission-critical, high-integrity backend platform serving two primary channels:
1. **Direct Mobile App Customers:** Retail consumers holding Egyptian Pound (EGP) digital wallets who inquire about bills, view transparent service fees upfront, pay from their wallet, and receive instant SMS and Push receipts.
2. **Retail Agents (POS Terminals):** Small shopkeepers operating PayLink terminals who top up customer wallets with cash and pay bills on behalf of walk-in customers, earning **40% of the service fee** as automated commission upon payment completion.

### 1.2 Core Financial Responsibility & Zero-Failure Guarantees
Because PayLink acts as a custodian of customer money in EGP, every design choice prioritizes financial correctness, end-to-end transaction monitoring, and regulatory auditability (CBE / FRA guidelines):
- **Append-Only Double-Entry Ledger (FR-5):** Wallet balances are never overwritten directly. Every movement appends immutable signed rows to `ledger_entries` (`AVAILABLE`, `HELD`, `REVENUE` buckets), so balances are strictly derived from the ledger:
  $$\text{Available Balance} = \sum \text{Ledger Entries}_{\text{AVAILABLE}}, \quad \text{Held Balance} = \sum \text{Ledger Entries}_{\text{HELD}}$$
- **Two-Phase Hold-Before-Commit & Strict `Unknown` Isolation:** Before calling an external biller, the full total (`bill_amount + service_fee`) moves to `FundsHeld`. If the biller explicitly refuses, paired `RELEASE_HOLD` ledger entries restore the customer's available balance (`Failed -> Refunded`). If a live biller exceeds the 10-second timeout, the payment enters `Unknown` with funds **kept held**—never auto-refunded—until 3 scheduled retries (`+1m`, `+5m`, `+15m`) or nightly settlement reconciliation proves non-payment.
- **Exact Decimal Arithmetic:** All monetary values use Python `Decimal` quantized to 2 decimal places (`ROUND_HALF_UP`) and PostgreSQL `NUMERIC(14,2)`, eliminating binary floating-point drift.
- **Protocol Isolation & Extensibility:** Heterogeneous utility billers—**ElectroCo** (REST/JSON v1 and Phase 2 signed piaster v2), **AquaCo** (slow SOAP/XML with overpayment rejection), **TopUpNet** (asynchronous REST + callback webhooks), and **NetCo** (daily batch CSV)—are isolated behind segregated Clean Architecture ports (`IBillerPaymentPort`, `IBillerInquiryPort`) and `BillerAdapterFactory`.
- **End-to-End Monitoring, Security & SEO:** Every request is secured via TLS 1.3 + JWT/RBAC, deduplicated via SHA-256 `Idempotency-Key`, traced end-to-end via `X-Correlation-ID` across `payment_state_transitions` and `audit_logs`, and exposes an SEO/Semantic OpenAPI 3.1 public catalog (`/catalog`, JSON-LD `schema.org/PaymentService`, `/sitemap.xml`) while enforcing `X-Robots-Tag: noindex, nofollow` on private transactional routes.

---

## 2. Team Roles & Phase Rotation Governance (Section 7)

Per Section 7 of the Student Brief, leadership roles rotate between Phase 1 and Phase 2:

| Role | Responsibilities | Phase 1 Lead (Due Nov 25) | Phase 2 Lead (Due Dec 18) |
| :--- | :--- | :--- | :--- |
| **Requirements & Product Lead** | SRS ownership, 40 Gherkin user stories, MoSCoW prioritization, ambiguity resolution, Hard Cases verification, demo script | Mahmoud Hashim (ID: 20246155 — Team Lead) | John Sameh (ID: 20246040) |
| **Architecture & Design Lead** | Clean Architecture 8-module boundaries, SOLID rules, 7 GoF patterns, 8 Mermaid diagrams, 17-table ER schema, Phase 2 ADRs & ElectroCo v2 | John Sameh (ID: 20246040) | Mohamed Tamer (ID: 20246094) |
| **Quality, Security & DevOps Lead** | Docker Compose stack, GitHub Actions CI/CD, Ruff + Bandit lint, Pytest >= 70% coverage gate, protected `main` branch, Prompt Log audit | Mohamed Tamer (ID: 20246094) | Mahmoud Hashim (ID: 20246155) |

---

## 3. Stakeholder Analysis (7 Stakeholder Groups)

| Stakeholder | Role & Perspective | Key Expectations & System Touchpoints |
| :--- | :--- | :--- |
| **End Customers (Basic & Verified)** | Mobile app users paying personal or family utility bills in EGP. | Instant bill inquiry; transparent server-computed fees; SMS + Push receipts; zero double charges; fast ledger hold release on failure; clear KYC upgrade path. |
| **Retail Agents** | Neighborhood shop owners operating PayLink POS terminals for cash walk-ins. | Fast checkout; customer cash top-ups; automatic 40% service-fee commission credited to agent wallet upon completion; itemized commission ledger statements. |
| **Utility Billers (ElectroCo, AquaCo, TopUpNet, NetCo)** | External electricity, water, mobile, and internet providers. | Exact protocol adherence (REST v1/v2, SOAP/XML, Async Webhook, Batch CSV); unique idempotent references; nightly settlement CSV reconciliation. |
| **Customer Support Employees** | Operations staff handling delayed payments, disputes, and fraud alerts. | Search any payment by reference with full `payment_state_transitions` timeline; manual account block/unblock; dispute refund approval; reconciliation discrepancy resolution. |
| **System Administrators** | Operations staff configuring billers, limits, fees, and promotional periods. | Runtime updates to `system_configurations` and `fee_rules` without redeployment; biller enable/disable; promotional campaign scheduling; daily totals dashboard. |
| **Finance & Reconciliation Team** | Internal accounting analysts auditing revenue, liabilities, and settlement files. | Zero ledger drift; exact `NUMERIC(14,2)` accounting; daily reconciliation discrepancy reports; verified fee revenue and agent commission payouts. |
| **Financial Regulators (CBE / FRA)** | External banking and telecom compliance authorities. | Enforced KYC tier caps (5,000 / 30,000 EGP); 60-second velocity fraud blocks; 100% tamper-evident `audit_logs`; zero floating-point errors; strict RBAC. |

---

## 4. System Modules & Clean Architecture Boundaries (All 8 Modules — Section 3.1)

Each of the **8 modules** owns an isolated package (`src/modules/<module_name>/`) structured into 4 Clean Architecture layers (`domain/`, `application/`, `ports/`, `infrastructure/`):

| # | Module | Package Name | Core Responsibility & Design Patterns |
| :--- | :--- | :--- | :--- |
| **1** | **Accounts & Wallet** | `accounts_wallet` | Customer/agent registration, JWT/RBAC, KYC tiers (`BASIC`/`VERIFIED`), wallets (`SELECT FOR UPDATE`), append-only `ledger_entries`, `payment_holds`, top-ups, refunds. |
| **2** | **Biller Catalog** | `biller_catalog` | Biller registry, services, dynamic required input schemas, min/max amounts, active/disabled status, public SEO JSON-LD `/catalog`. |
| **3** | **Payment Processing** | `payment_processing` | Section 2.2 payment orchestrator (`PayBillUseCase`), SHA-256 `Idempotency-Key` engine, **State Pattern** (8 states), `payment_state_transitions`, dispute `refund_requests`. |
| **4** | **Biller Integration** | `biller_integration` | **Adapter** & **Factory** patterns behind ISP-segregated `IBillerPaymentPort` / `IBillerInquiryPort`, ElectroCo v1/v2 (HMAC-SHA256 + piasters), AquaCo SOAP, TopUpNet Async, NetCo CSV, 10s timeout, **Command Pattern** retries. |
| **5** | **Fees & Commissions** | `fees_commissions` | **Strategy Pattern** (Fixed, Percentage+Min, Tiered) + **Decorator Pattern** (`PromotionalZeroFeeDecorator`), runtime `fee_rules`, and 40% `CommissionCalculator`. |
| **6** | **Notifications** | `notifications` | **Observer Pattern** (`SMSNotificationObserver`, `PushNotificationObserver`, `EmailObserver`), bilingual templates, and **Command Pattern** 3-retry resilience (`UNDELIVERED` fallback). |
| **7** | **Fraud Checks** *(extra)* | `fraud_checks` | **Chain of Responsibility** (`BlockedAccountRule -> SingleLimitRule -> DailyLimitRule -> VelocityWindowRule`) with automatic 10-minute velocity blocks. |
| **8** | **Reconciliation** *(extra)* | `reconciliation` | Nightly settlement CSV ingestion (`settlement_batches`), automatic `Unknown` resolution, and `reconciliation_discrepancies` workflow for support review. |

---

## 5. Configurable Business Rules Matrix (Section 2.6 — Stored in Configuration, Never Hardcoded)

| Rule Name | `system_configurations` Key | Fixed Brief Value | Owning Module |
| :--- | :--- | :--- | :--- |
| Basic Daily Limit | `daily_limit_basic_egp` | `5000.00` EGP | `fraud_checks` |
| Verified Daily Limit | `daily_limit_verified_egp` | `30000.00` EGP | `fraud_checks` |
| Minimum Single Payment | `single_payment_min_egp` | `5.00` EGP | `fraud_checks` / `biller_catalog` |
| Maximum Single Payment | `single_payment_max_egp` | `10000.00` EGP | `fraud_checks` / `biller_catalog` |
| Electricity & Water Fee | `fee_utility_fixed_egp` | `2.50` EGP (Fixed) | `fees_commissions` |
| Mobile Top-Up Fee | `fee_mobile_pct` / `fee_mobile_min_egp` | `0.015` (1.5%), min `1.00` EGP | `fees_commissions` |
| Internet Tiered Fee | `fee_internet_threshold_egp` / `low` / `high` | `2.00` EGP (`<= 200.00`), `4.00` EGP (`> 200.00`) | `fees_commissions` |
| Promotion Zero-Fee Period | `promo_biller_code` / `valid_from` / `valid_until` | `0.00` EGP for chosen biller during configured dates | `fees_commissions` |
| Agent Commission Rate | `agent_commission_rate` | `0.40` (40% of service fee, credited on `Completed`) | `fees_commissions` |
| Velocity Fraud Threshold | `velocity_max_count` / `window_sec` / `block_min` | `> 5` payments in `60` sec -> blocked `10` min | `fraud_checks` |
| Live Biller Timeout | `live_biller_timeout_sec` | `10` seconds -> transitions to `Unknown` | `biller_integration` |
| Unknown Re-Query Schedule | `unknown_retry_delays_min` | `[1, 5, 15]` minutes (3 retries before reconciliation) | `biller_integration` |
| Notification Retry Limit | `notification_max_retries` | `3` retries (4 total attempts) -> `UNDELIVERED` | `notifications` |
| Monetary Precision | `currency_decimal_places` / `rounding_mode` | Exact `Decimal` / `NUMERIC(14,2)`, `ROUND_HALF_UP` | All Modules |

---

## 6. Functional Requirements & User Stories (40 Complete User Stories — MoSCoW)

All **28 core functional requirements (`FR-1` to `FR-28`)** from Section 3.2 are preserved in full, plus **12 additional engineering user stories (`FR-29` to `FR-40`)** covering concurrency Hard Case #4, NetCo batch CSV, ElectroCo v2 change-request readiness, JWT/RBAC security, end-to-end `X-Correlation-ID` monitoring, ledger integrity checks, health checks, promotions, agent management, discrepancy resolution, SEO/OpenAPI catalog, and bilingual templates.

### Module 1: Accounts & Wallet Management

#### US-01 (FR-1): Customer Registration with Basic Verification Level
- **Priority:** `MUST HAVE`
- **User Story:** *As a new user, I want to register a PayLink customer account with my Egyptian National ID, mobile number, and password so that I receive an EGP wallet initialized at the `BASIC` verification level.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Successful customer onboarding
    Given an unregistered mobile "+201012345678" and valid 14-digit National ID "29801011234567"
    When the user submits POST /api/v1/accounts/register with valid credentials
    Then a customer account is created with status "ACTIVE", role "CUSTOMER", and verification_level "BASIC" (5,000.00 EGP daily limit)
    And a linked EGP wallet is provisioned with 0.00 available balance and 0.00 held balance
    And an immutable audit_logs row records actor, timestamp, and action "REGISTER_ACCOUNT".

  Scenario: Duplicate mobile number or National ID rejected
    Given a user already exists with mobile "+201012345678"
    When another registration request arrives with the same mobile number
    Then the API returns HTTP 409 Conflict ("ACCOUNT_ALREADY_EXISTS") and creates no wallet.
  ```

#### US-02 (FR-2): Upgrade Customer Account to Verified KYC Tier
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a basic customer, I want my account upgraded to `VERIFIED` after KYC verification so that my daily payment limit increases from 5,000.00 EGP to 30,000.00 EGP.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Successful verification tier upgrade
    Given a customer with verification_level "BASIC" and approved KYC documentation
    When an authorized support or admin user invokes PATCH /api/v1/accounts/{account_id}/verify
    Then verification_level updates to "VERIFIED" and fraud checks apply the 30,000.00 EGP daily limit
    And audit_logs records actor_id, previous tier "BASIC", new tier "VERIFIED", and reason.
  ```

#### US-03 (FR-3): View Wallet Balance (Available & Held) and Ledger History
- **Priority:** `MUST HAVE`
- **User Story:** *As an authenticated customer, I want to inspect my wallet's available balance, held balance, and chronological transaction history so that I always know my exact financial position.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Inspecting wallet with active payment hold
    Given a wallet with +1,000.00 EGP credited top-ups and a 352.50 EGP active hold
    When the customer calls GET /api/v1/wallets/{wallet_id} and GET /api/v1/wallets/{wallet_id}/transactions
    Then the system computes available_balance="647.50", held_balance="352.50", currency="EGP" strictly from ledger_entries
    And returns paginated ledger movements sorted descending by created_at.
  ```

#### US-04 (FR-4): Wallet Top-Up via Simulated Card or Agent Cash
- **Priority:** `MUST HAVE`
- **User Story:** *As a customer, I want to top up my wallet using a simulated bank card or cash deposited at a retail agent terminal so that I have available EGP funds to pay utility bills.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Successful wallet top-up with idempotency
    Given an active wallet with 200.00 EGP available balance and Idempotency-Key "topup-001"
    When POST /api/v1/wallets/{wallet_id}/topups submits 500.00 EGP via SIMULATED_CARD or AGENT_CASH
    Then a ledger_entries row (bucket="AVAILABLE", entry_type="TOPUP", amount=+500.00) is appended
    And available balance evaluates to 700.00 EGP and audit_logs records the deposit.

  Scenario: Reject non-positive top-up amount
    Given an active wallet
    When a top-up of 0.00 EGP or -50.00 EGP is submitted
    Then the API returns HTTP 422 Unprocessable Entity and appends zero ledger rows.
  ```

#### US-05 (FR-5): Strict Append-Only Ledger Accounting
- **Priority:** `MUST HAVE`
- **User Story:** *As a compliance auditor, I want every balance change to append immutable rows to `ledger_entries` and wallet balances to be computed from the ledger so that money can never be overwritten silently.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Mathematical balance derivation invariant
    Given any financial operation (top-up, hold, capture, release, fee, commission, dispute refund)
    When the database transaction commits
    Then paired NUMERIC(14,2) rows are appended to ledger_entries
    And available_balance equals SUM(amount) WHERE ledger_bucket='AVAILABLE'
    And held_balance equals SUM(amount) WHERE ledger_bucket='HELD'
    And UPDATE or DELETE operations on ledger_entries are strictly prohibited.
  ```

---

### Module 2: Biller Catalog Management

#### US-06 (FR-6): Admin Management of Billers and Services
- **Priority:** `MUST HAVE`
- **User Story:** *As a system administrator, I want to add, edit, enable, and disable billers and utility services so that PayLink can onboard new providers or pause malfunctioning billers immediately.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Disabling a biller blocks new transactions
    Given an active biller "ELECTROCO"
    When an admin sends PATCH /api/v1/admin/billers/ELECTROCO with is_active=false
    Then new bill inquiries and payments targeting ELECTROCO fail with HTTP 422 ("BILLER_DISABLED")
    And in-flight payments remain unaffected and audit_logs captures before/after JSON.
  ```

#### US-07 (FR-7): Customer Discovery of Active Billers & Required Input Fields
- **Priority:** `MUST HAVE`
- **User Story:** *As a customer or client app, I want to view the list of active billers along with the required input fields each service demands so that users enter valid meter or phone numbers.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Querying active biller catalog
    Given active billers (ElectroCo, AquaCo, TopUpNet, NetCo) and one disabled biller
    When GET /api/v1/billers is called
    Then only active billers are returned with category, protocol_type, min_amount, max_amount, and required_input_fields regex schemas.
  ```

---

### Module 3: Payment Processing & Lifecycle

#### US-08 (FR-8): Pre-Payment Bill Inquiry with Authoritative Fee & Total Breakdown
- **Priority:** `MUST HAVE`
- **User Story:** *As a customer, I want to run a bill inquiry using my meter or account number and see the exact bill amount, server-calculated service fee, and total before authorizing payment.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Live bill inquiry for ElectroCo
    Given Sara enters meter_number "123456789" for ELECTROCO
    When POST /api/v1/bills/inquire is invoked
    Then ElectroCoAdapter retrieves 350.00 EGP due, FixedFeeStrategy computes 2.50 EGP server-side
    And the API returns bill_amount="350.00", service_fee="2.50", total_amount="352.50", and an inquiry_reference.
  ```

#### US-09 (FR-9): Pay a Utility Bill from the Digital Wallet
- **Priority:** `MUST HAVE`
- **User Story:** *As a customer, I want to pay a utility bill directly from my wallet so that the biller receives payment, PayLink collects its fee, and I receive a confirmed receipt.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Successful end-to-end electricity payment
    Given Sara has 500.00 EGP available balance, passes fraud checks, and submits POST /api/v1/payments for 350.00 EGP
    When PayBillUseCase recomputes service_fee="2.50" (total="352.50"), holds funds, and calls ElectroCoAdapter
    And ElectroCo responds 200 OK ("PAID", ref="ELEC-99421") within 10 seconds
    Then payment transitions Initiated -> FundsHeld -> SentToBiller -> Completed
    And hold is captured, PayLink fee revenue (+2.50 EGP) is credited, SMS & Push are dispatched, and remaining available balance is 147.50 EGP.
  ```

#### US-10 (FR-10): Idempotent Payment Execution (Hard Case #1)
- **Priority:** `MUST HAVE`
- **User Story:** *As a mobile app client over a slow network, I want repeated payment requests carrying the same `Idempotency-Key` to return the original result without creating a second charge.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Duplicate payment retry returns cached receipt
    Given a payment with Idempotency-Key "pay-sara-001" already reached Completed
    When the mobile app resends POST /api/v1/payments with Idempotency-Key "pay-sara-001" and identical body
    Then Idempotency middleware returns the stored response_payload from idempotency_keys with HTTP 200
    And zero additional holds, ledger entries, or biller calls occur.

  Scenario: Same Idempotency-Key reused with different payload rejected
    Given Idempotency-Key "pay-sara-001" was recorded with request_sha256 for 350.00 EGP
    When a client sends "pay-sara-001" with amount 500.00 EGP
    Then the API returns HTTP 409 Conflict ("IDEMPOTENCY_KEY_PAYLOAD_MISMATCH").
  ```

#### US-11 (FR-11): Strict Section 2.5 Payment State Machine Enforcement
- **Priority:** `MUST HAVE`
- **User Story:** *As a domain architect, I want the State Pattern to permit only the exact legal transitions defined in Section 2.5 so that invalid or double transitions are impossible.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Rejecting illegal state transition
    Given a payment currently in state "Unknown", "Completed", "Rejected", or "Refunded"
    When any caller invokes an illegal transition (e.g., Unknown -> Refunded or Completed -> Failed)
    Then IPaymentState raises InvalidPaymentStateTransitionError and leaves state and ledger untouched.
  ```

#### US-12 (FR-12): Pre-Biller Fund Hold & Automatic Ledger Release on Failure (Hard Case #3)
- **Priority:** `MUST HAVE`
- **User Story:** *As a risk controller, I want funds moved from available to held balance before calling any biller, and released back via immutable ledger entries if the biller refuses.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: AquaCo refuses overpayment with SOAP Fault
    Given 352.50 EGP is held in FundsHeld and dispatched to AquaCo
    When AquaCo returns SOAP Fault "ERR_AMOUNT_EXCEEDS_BILL"
    Then payment transitions SentToBiller -> Failed -> Refunded
    And payment_holds.status updates to "RELEASED" with paired ledger_entries (HELD -352.50, AVAILABLE +352.50)
    And the customer receives both an SMS and Push notification stating the clear refusal reason.
  ```

#### US-13 (FR-13): Live Biller 10-Second Timeout -> `Unknown` & Scheduled Retries (Hard Case #2)
- **Priority:** `MUST HAVE`
- **User Story:** *As a reliability engineer, I want any live biller call exceeding 10 seconds to transition to `Unknown` while keeping funds held, and automatically re-query the biller at +1m, +5m, and +15m before waiting for reconciliation.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: ElectroCo takes 12 seconds to answer
    Given a payment in SentToBiller with 352.50 EGP held
    When ElectroCo does not respond within 10.0 seconds
    Then payment transitions SentToBiller -> Unknown and funds REMAIN HELD (never auto-refunded)
    And the customer receives HTTP 202 ("Payment is being processed")
    And RequeryUnknownPaymentCommand is scheduled up to 3 times at +1m, +5m, and +15m.
  ```

#### US-14 (FR-14): Asynchronous TopUpNet Callback Ingestion & Deduplication (Hard Case #6)
- **Priority:** `MUST HAVE`
- **User Story:** *As an integration engineer, I want PayLink to accept asynchronous webhook callbacks from `TopUpNet` and safely ignore duplicate callbacks so a payment completes at most once.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: TopUpNet delivers duplicate success webhook
    Given a TopUpNet payment is pending after initial "accepted" reply
    When POST /api/v1/callbacks/topupnet arrives twice with status="success" for the same reference
    Then the first callback transitions payment to Completed and captures the hold once
    And the second callback is logged as a duplicate in audit_logs, returns HTTP 200 OK, and makes zero ledger mutations.
  ```

---

### Module 4: Biller Integration

#### US-15 (FR-15): Multi-Protocol Biller Adapters Behind Clean Ports (Hard Case #8)
- **Priority:** `MUST HAVE`
- **User Story:** *As a system architect, I want dedicated adapters for ElectroCo (REST/JSON), AquaCo (SOAP/XML), TopUpNet (Async Webhook), and NetCo (Daily Batch CSV) behind ISP-segregated ports so adding a new biller never touches existing modules.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Protocol-agnostic orchestration via Adapter and Factory
    Given PayBillUseCase needs to pay ElectroCo, AquaCo, TopUpNet, or a newly added 5th biller (e.g., GasCo)
    When BillerAdapterFactory.getPaymentAdapter(biller_code, active_version) resolves the concrete adapter
    Then PayBillUseCase calls the same IBillerPaymentPort interface with zero protocol-specific branching
    And adding GasCo modifies zero files outside biller_integration and configuration.
  ```

---

### Module 5: Fees & Commissions

#### US-16 (FR-16): Exact-Decimal Fee Strategies & Promotional Zero-Fee Override
- **Priority:** `MUST HAVE`
- **User Story:** *As a product manager, I want service fees calculated accurately using Strategy + Decorator patterns for electricity/water (2.50 EGP), mobile top-up (1.5%, min 1.00 EGP), internet (2.00 <= 200, 4.00 > 200), and 0.00 EGP during active promotions.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario Outline: Exact decimal fee strategy matrix
    Given the active fee rules from Section 2.6
    When IFeeStrategy calculates the fee for <category> with amount <bill_amount> and promo_active=<promo>
    Then the exact Decimal service fee returned equals <expected_fee>

    Examples:
      | category    | bill_amount | promo | expected_fee |
      | ELECTRICITY | 350.00      | false | 2.50         |
      | WATER       | 120.00      | false | 2.50         |
      | MOBILE      | 50.00       | false | 1.00         |
      | MOBILE      | 200.00      | false | 3.00         |
      | INTERNET    | 200.00      | false | 2.00         |
      | INTERNET    | 200.01      | false | 4.00         |
      | ELECTRICITY | 350.00      | true  | 0.00         |
  ```

#### US-17 (FR-17): Retail Agent Payment & 40% Commission Crediting
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a retail agent, I want to pay a bill on behalf of a walk-in customer from my terminal and earn 40% of the service fee credited to my agent wallet once the payment completes.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Agent earns 40% commission strictly upon payment completion
    Given an authenticated retail agent executes a 350.00 EGP electricity payment (2.50 EGP fee)
    When the payment transitions to Completed
    Then CommissionCalculator credits 1.00 EGP (40% of 2.50 EGP) to the agent wallet via a COMMISSION ledger entry
    And PayLink records 1.50 EGP net fee income in REVENUE ledger entries.

  Scenario: Zero commission if payment fails
    Given an agent-initiated payment transitions to Failed -> Refunded
    Then zero commission ledger entry is posted to the agent wallet.
  ```

---

### Module 6: Fraud Checks & Operational Controls

#### US-18 (FR-18): Single-Payment (5–10,000 EGP) & Daily Tier Limit Checks
- **Priority:** `MUST HAVE`
- **User Story:** *As a risk officer, I want payments outside the 5.00–10,000.00 EGP single-payment range or exceeding the customer's daily tier limit (5,000 EGP Basic / 30,000 EGP Verified) rejected before placing a hold.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Rejecting payment exceeding Basic daily limit
    Given a BASIC customer already has 4,800.00 EGP in Completed or active held payments today
    When the customer attempts a 300.00 EGP bill payment (5,100.00 > 5,000.00 EGP)
    Then DailyLimitRule transitions the payment Initiated -> Rejected with reason "DAILY_LIMIT_EXCEEDED"
    And zero wallet hold is created.

  Scenario: Rejecting single payment below 5.00 EGP or above 10,000.00 EGP
    Given a VERIFIED customer submits a payment of 4.00 EGP or 10,500.00 EGP
    Then SingleLimitRule rejects with "BELOW_MINIMUM_AMOUNT" or "ABOVE_MAXIMUM_AMOUNT".
  ```

#### US-19 (FR-19): Velocity Rule (>5 Payments in 60 Seconds Auto-Blocks for 10 Minutes)
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a fraud engineer, I want any account submitting more than 5 payment attempts within 60 seconds to be automatically blocked for 10 minutes and the 6th request rejected.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Automatic 10-minute velocity freeze on 6th attempt
    Given an account has initiated 5 payments within the last 60 seconds
    When a 6th payment request arrives within that rolling 60-second window
    Then VelocityWindowRule rejects with HTTP 429 ("VELOCITY_LIMIT_EXCEEDED")
    And sets users.blocked_until = NOW() + 10 minutes and writes an audit_logs alert
    And subsequent requests during the 10-minute window are rejected by BlockedAccountRule.
  ```

#### US-20 (FR-20): Support Payment Search by Reference & Full Lifecycle History
- **Priority:** `MUST HAVE`
- **User Story:** *As a support employee, I want to search any payment by its unique reference and view its full state transition history, ledger entries, retry attempts, and notification statuses.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Retrieving complete forensic timeline for support
    Given an authenticated SUPPORT user searches payment "PAY-20261122-0001"
    When GET /api/v1/support/payments/PAY-20261122-0001 is called
    Then the response returns the payment record, ordered payment_state_transitions, linked ledger_entries, notifications, and X-Correlation-ID.
  ```

#### US-21 (FR-21): Support Manual Account Block and Unblock
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a support employee, I want to manually block compromised customer accounts and unblock cleared accounts with an audited justification.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Support freezes and unfreezes an account
    Given an authenticated SUPPORT employee and a target account_id
    When POST /api/v1/support/accounts/{id}/block (or /unblock) is submitted with a non-empty reason
    Then users.status updates to BLOCKED (or ACTIVE with blocked_until=NULL)
    And audit_logs records support actor_id, timestamp, and justification.
  ```

---

### Module 7: Notifications & Configuration

#### US-22 (FR-22): Customer SMS and Push Notifications on Completion & Failure
- **Priority:** `MUST HAVE`
- **User Story:** *As a customer, I want to receive both an SMS and a Push notification when my payment completes or fails and is refunded so that I have immediate proof of outcome.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Dual-channel receipt dispatch via Observer pattern
    Given a payment reaches Completed or Failed -> Refunded
    When IDomainEventBus publishes PaymentCompletedEvent or PaymentFailedAndRefundedEvent
    Then SMSNotificationObserver and PushNotificationObserver asynchronously send templated messages containing reference, biller, amount, and outcome.
  ```

#### US-23 (FR-23): Notification Retry Policy (3 Retries Then `UNDELIVERED` — Hard Case #5)
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a reliability engineer, I want failed SMS or email notifications retried 3 times and then marked `UNDELIVERED` without rolling back or failing the underlying completed payment.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: SMS gateway outage does not affect payment completion
    Given the SMS gateway returns HTTP 503 when a payment completes
    When initial delivery and 3 RetryNotificationCommand attempts all fail
    Then the payment remains Completed with captured funds
    And the notifications row records attempt_count=4, delivery_status="UNDELIVERED", and last_error.
  ```

#### US-24 (FR-24): Runtime Configuration Updates Without Redeploying
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a system administrator, I want to edit fee values, promotional windows, and payment limits at runtime so that business updates take effect immediately without container restarts.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Dynamic fee update takes effect immediately
    Given electricity fixed fee is 2.50 EGP in fee_rules / system_configurations
    When an ADMIN submits PUT /api/v1/admin/config/business-rules updating it to 3.00 EGP
    Then the very next bill inquiry calculates 3.00 EGP without redeploying
    And audit_logs stores old and new JSON values with admin actor_id.
  ```

#### US-25 (FR-25): 100% Immutable Audit Logging for Money Movements & Admin Actions
- **Priority:** `MUST HAVE`
- **User Story:** *As an internal auditor, I want 100% of money movements and administrative/support actions written to an immutable audit log recording who, when, what, and why.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Mandatory audit coverage on all financial and admin mutations
    Given any ledger entry, hold action, biller edit, config update, verification upgrade, or account block
    When the transaction commits
    Then an immutable audit_logs row is persisted with actor_id, actor_role, action_type, entity_type, entity_id, reason, before_state, after_state, correlation_id, and UTC created_at.
  ```

---

### Module 8: Reconciliation, Disputes & Analytics

#### US-26 (FR-26): Nightly Settlement File Ingestion & Discrepancy Report (Hard Case #7)
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a finance analyst, I want PayLink to compare nightly biller settlement CSV files against internal payment records, resolve lingering `Unknown` payments, and flag discrepancies for support review.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Reconciling settlement file containing a Failed internal payment and Unknowns
    Given ElectroCo uploads a settlement CSV containing:
      - Payment A (Paid in CSV, Failed in PayLink — Hard Case #7)
      - Payment B (Paid in CSV, Unknown in PayLink)
      - Payment C (Absent from CSV, Unknown in PayLink)
    When POST /api/v1/admin/reconciliation/run executes
    Then Payment A is flagged in reconciliation_discrepancies as "PAID_AT_BILLER_FAILED_INTERNAL"
    And Payment B transitions Unknown -> Completed and captures its held funds
    And Payment C transitions Unknown -> Failed -> Refunded and releases its held funds via ledger entries
    And a summary row is persisted in settlement_batches.
  ```

#### US-27 (FR-27): Post-Completion Dispute Refund Request & Support Approval
- **Priority:** `COULD HAVE`
- **User Story:** *As a customer who paid a bill in error, I want to submit a refund request on a `Completed` payment so that support can review and approve a compensating credit to my wallet.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Compensating credit keeps Completed payment immutable
    Given a Completed payment of 352.50 EGP (final state per Section 2.5)
    When the customer submits POST /api/v1/payments/{id}/refund-requests and support approves via POST /api/v1/support/refund-requests/{req_id}/approve
    Then a compensating DISPUTE_REFUND ledger entry (+352.50 EGP) credits the customer's AVAILABLE bucket
    And Payment.status remains "Completed" (preserving FSM finality) while refund_requests.status updates to "APPROVED" and audit_logs records approval.
  ```

#### US-28 (FR-28): Admin Daily Totals & Per-Biller Failure Analytics
- **Priority:** `COULD HAVE`
- **User Story:** *As an executive admin, I want daily aggregated totals of payments, gross volume, service fees earned, agent commissions paid, and per-biller failures so that I can monitor platform health.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Querying daily financial and reliability totals
    When an ADMIN calls GET /api/v1/admin/reports/daily-totals?date=2026-11-22
    Then the API returns exact NUMERIC(14,2) aggregations for total_volume_egp, total_fees_earned_egp, total_commissions_paid_egp, plus per-biller Completed, Failed, and Unknown counts.
  ```

---

### Extended Requirements: Concurrency, Change Request, Security, Monitoring & SEO (`US-29` – `US-40`)

#### US-29 (FR-29): Concurrent Same-Wallet Double-Spend Prevention (Hard Case #4)
- **Priority:** `MUST HAVE`
- **User Story:** *As a financial integrity engineer, I want two simultaneous payments from the same wallet whose balance covers only one to be serialized at the database level so that exactly one succeeds and the wallet balance never goes negative.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Two concurrent 350.00 EGP payments on a 400.00 EGP wallet
    Given a wallet with exactly 400.00 EGP available balance
    When two distinct POST /api/v1/payments requests of 352.50 EGP arrive at the same millisecond
    Then PostgreSQL SELECT ... FOR UPDATE serializes access to the wallet row
    And exactly one payment places the 352.50 EGP hold and proceeds
    And the second sees remaining available_balance 47.50 EGP and transitions Initiated -> Rejected ("INSUFFICIENT_FUNDS")
    And the available balance never drops below 0.00 EGP.
  ```

#### US-30 (FR-30): NetCo Daily Batch CSV Export & Next-Morning Result Ingestion
- **Priority:** `COULD HAVE`
- **User Story:** *As a batch operations scheduler, I want `NetCo` internet payments exported once daily to a CSV batch file and resolved the next morning from NetCo's result CSV without requiring live bill inquiry.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Daily NetCo CSV export and next-morning settlement
    Given 50 NetCo payments held in SentToBiller/Unknown awaiting daily batch cut-off
    When NetCoBatchCsvAdapter exports the daily payment CSV and ingests the next-morning result CSV
    Then confirmed rows transition to Completed (capturing holds) and rejected rows transition to Failed -> Refunded (releasing holds)
    And NetCo never implements IBillerInquiryPort (Interface Segregation Principle).
  ```

#### US-31 (FR-31): ElectroCo API v2 Signed Piaster Upgrade Containment (Phase 2 Change Request)
- **Priority:** `MUST HAVE`
- **User Story:** *As a software architect, I want upgrading ElectroCo from API v1 (EGP pounds, unsigned) to API v2 (piasters, renamed fields, HMAC-SHA256 signature) to touch only `biller_integration` and configuration.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Zero-impact absorption of ElectroCo API v2
    Given ElectroCo announces API v2 (amounts in integer piasters = EGP * 100, renamed payload keys, X-Signature HMAC-SHA256)
    When billers.active_api_version is switched to "v2" and ElectroCoV2Adapter is registered in BillerAdapterFactory
    Then ElectroCo payments convert 350.00 EGP to 35000 piasters and sign requests cleanly
    And git diff shows 0 modified lines in accounts_wallet, payment_processing, fees_commissions, fraud_checks, notifications, or reconciliation.
  ```

#### US-32 (FR-32): JWT Authentication, Argon2id Passwords & RBAC Endpoint Enforcement
- **Priority:** `MUST HAVE`
- **User Story:** *As a security architect, I want all private API endpoints protected by JWT authentication and strict role-based access control (`CUSTOMER`, `AGENT`, `SUPPORT`, `ADMIN`) so unauthorized actors cannot access wallets or admin operations.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Enforcing role separation on admin and support routes
    Given an authenticated user with role "CUSTOMER"
    When the customer calls PUT /api/v1/admin/config/business-rules or POST /api/v1/support/accounts/{id}/block
    Then the RBAC guard rejects the request with HTTP 403 Forbidden and logs a security audit event.
  ```

#### US-33 (FR-33): End-to-End `X-Correlation-ID` Request Tracing & Real-Time Transaction Monitoring
- **Priority:** `SHOULD HAVE`
- **User Story:** *As an operations engineer, I want every incoming API request tagged with an `X-Correlation-ID` propagated across structured logs, database rows, biller HTTP calls, and audit records so every transaction is monitored end-to-end.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: End-to-end trace propagation across layers
    Given an incoming POST /api/v1/payments request with or without an X-Correlation-ID header
    When the request executes through API, Wallet, Biller Adapter, and AuditLog
    Then a UUID correlation_id is generated if absent, echoed in the HTTP response header, forwarded to external biller headers, and stored in payments, payment_state_transitions, ledger_entries, and audit_logs.
  ```

#### US-34 (FR-34): Automated Ledger-to-Balance Mathematical Reconciliation Invariant
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a chief financial officer, I want an automated invariant check verifying that all wallet ledger buckets, active holds, and fee revenue accounts sum with zero discrepancy.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Running automated ledger integrity verification
    When GET /api/v1/admin/audit/ledger-integrity executes
    Then the system asserts for every wallet that SUM(HELD ledger entries) equals SUM(ACTIVE payment_holds)
    And asserts zero negative AVAILABLE balances across all accounts, returning HTTP 200 ("VERIFIED") or alerting on any drift.
  ```

#### US-35 (FR-35): Deep Health Check & Per-Biller Fault Isolation Probe (`/health`)
- **Priority:** `MUST HAVE`
- **User Story:** *As a DevOps engineer, I want a deep `/health` endpoint reporting application status, PostgreSQL readiness, and per-biller connectivity so CI/CD deployment gates and monitoring tools detect failures immediately.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Deep health verification during deployment and partial biller outage
    Given PostgreSQL 16 is reachable and ElectroCo is healthy while AquaCo is unreachable
    When GET /health is queried
    Then the API returns HTTP 200 with app="healthy", database="connected", and per-biller status (ElectroCo="up", AquaCo="degraded")
    And ElectroCo payments continue succeeding with 0% degradation (NFR-3).
  ```

#### US-36 (FR-36): Scheduled Promotional Zero-Fee Campaign Management
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a marketing administrator, I want to configure start and end timestamps for a zero-fee promotion on a chosen biller so that discounts activate and expire automatically without manual intervention.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Time-bounded automatic promotion activation and expiry
    Given a promotion for ELECTROCO configured from 2026-12-01T00:00Z to 2026-12-07T23:59Z
    When a customer pays ElectroCo inside the window, PromotionalZeroFeeDecorator returns 0.00 EGP
    And when a customer pays ElectroCo after 2026-12-07T23:59Z, the wrapped FixedFeeStrategy automatically resumes 2.50 EGP.
  ```

#### US-37 (FR-37): Retail Agent Terminal Onboarding & Commission Ledger Statement
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a retail shop owner, I want my POS terminal onboarded with a unique `terminal_id` and to view an itemized statement of all 40% commissions earned across my assisted payments.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Viewing itemized agent commission history
    Given an active agent terminal "TERM-CAIRO-042" with 15 completed assisted payments
    When the agent calls GET /api/v1/agents/{agent_id}/commissions
    Then the API returns total commissions earned (exact Decimal) and every linked payment reference and COMMISSION ledger entry.
  ```

#### US-38 (FR-38): Support Resolution Workflow for Reconciliation Discrepancies
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a support/finance specialist, I want to view flagged nightly reconciliation discrepancies (`PAID_AT_BILLER_FAILED_INTERNAL`, `LATE_CALLBACK_ON_FINAL`, `AMOUNT_MISMATCH`), attach investigation notes, and mark them resolved.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Reviewing and resolving a Hard Case #7 discrepancy
    Given a discrepancy row with resolution_status="OPEN" for a payment Paid at ElectroCo but Failed in PayLink
    When a support officer calls PATCH /api/v1/support/reconciliation/discrepancies/{id} with status="RESOLVED" and support_notes
    Then the discrepancy updates with timestamp and reviewer ID and logs an audit_logs entry.
  ```

#### US-39 (FR-39): SEO-Compliant Public Biller Catalog & OpenAPI 3.1 Discoverability
- **Priority:** `SHOULD HAVE`
- **User Story:** *As a platform product owner, I want public biller discovery and API docs (`/catalog`, `/docs`, `/sitemap.xml`) to follow SEO best practices while preventing search engines from indexing sensitive wallet/payment/admin endpoints.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Semantic public catalog vs private noindex enforcement
    When a crawler or browser requests GET /catalog or GET /sitemap.xml
    Then /catalog serves valid JSON-LD (schema.org/PaymentService), canonical headers, and ETag caching
    And any response under /api/v1/wallets/*, /api/v1/payments/*, /api/v1/support/*, or /api/v1/admin/* includes header "X-Robots-Tag: noindex, nofollow".
  ```

#### US-40 (FR-40): Bilingual Notification Templates (Arabic & English) Management
- **Priority:** `COULD HAVE`
- **User Story:** *As an operations manager serving Egyptian customers, I want configurable Arabic and English templates for SMS, Push, and Email receipts and failure alerts so messages stay clear and consistent.*
- **Acceptance Criteria:**
  ```gherkin
  Scenario: Rendering localized receipt template on payment completion
    Given customer locale preference "ar-EG" and template "PAYMENT_COMPLETED"
    When SMSNotificationObserver formats the receipt for 350.00 EGP to ElectroCo (Ref PAY-2026-001)
    Then the rendered message injects exact decimal amount, biller name, and reference and stores the final text in notifications.rendered_message.
  ```

---

## 7. Non-Functional Requirements (10 Measurable Quality Attributes — Section 3.3)

| ID | Quality Attribute | Quantitative Target | Automated Verification & Measurement in CI / Tests |
| :--- | :--- | :--- | :--- |
| **NFR-1** | **Correctness & Concurrency Safety** | **0 double charges**, **0 negative balances**, **0 floating-point drift** across 100 concurrent duplicate/competing requests (Hard Cases #1, #4, #6). | Concurrency integration test using PostgreSQL `SELECT ... FOR UPDATE`, `idempotency_keys` unique constraint, and `Decimal` / `NUMERIC(14,2)` assertions. |
| **NFR-2** | **Performance & Throughput** | Sustained **>= 100 payments/sec for 60 seconds** (6,000+ payments) against mock billers; **p95 latency < 250 ms** (excl. slow biller sleep); **0% unhandled 5xx**. | Locust / `pytest-benchmark` load test run against Docker Compose stack outputting JSON throughput & latency report. |
| **NFR-3** | **Resilience & Fault Isolation** | **100% availability for healthy billers** during another biller's outage or 12s timeout; **100% payment completion** during SMS gateway outage (Hard Cases #2, #5). | Fault-injection integration tests asserting strict 10.0s per-biller timeout and decoupled Observer notification retries. |
| **NFR-4** | **Modifiability & OCP Containment** | Adding a new biller or upgrading ElectroCo to API v2 modifies **0 lines outside `biller_integration` and configuration** (100% containment, Hard Case #8). | Verified via `git diff --stat` during ElectroCo v2 change request and automated import-boundary tests. |
| **NFR-5** | **Auditability & Ledger Integrity** | **100% of money movements and admin/support actions** write an immutable `audit_logs` row (`who`, `when`, `what`, `why`, `correlation_id`); **0.00 EGP** balance vs. ledger drift. | Automated post-test database invariant verifying `SUM(ledger_entries)` matches wallet balances and 100% audit coverage. |
| **NFR-6** | **Testability & Coverage Gate** | **>= 70% line coverage** (team stretch target: **>= 85%**) on domain and application logic, enforced automatically on every push. | GitHub Actions executes `pytest --cov=src --cov-fail-under=70` and uploads coverage artifacts. |
| **NFR-7** | **Security & Anti-Fraud** | **100% of private routes** enforce JWT + RBAC; Argon2id hashing; HMAC-SHA256 on ElectroCo v2; velocity block triggers within **< 200 ms** on 6th request in 60s; **0 hardcoded secrets**. | RBAC authorization suite, velocity flood test, and Ruff security lint rules (`S` / Bandit). |
| **NFR-8** | **Observability & Transaction Monitoring** | **100% of API requests** propagate `X-Correlation-ID`; **100% of payment transitions** record `latency_ms` & `error_code` in `payment_state_transitions`; `/health` responds in **< 50 ms**. | Integration assertions validating response `X-Correlation-ID` headers, transition rows, and deep `/health` latency. |
| **NFR-9** | **Availability & Rollback Recoverability** | Container stack cold-starts and passes `/health` in **< 15 seconds** from a clean clone; documented rollback restores last known-good Docker image tag in **< 60 seconds**. | Verified via clean `docker compose up --build` check in CI and Phase 2 local deployment rollback drill. |
| **NFR-10** | **SEO & Semantic API Compliance** | **100% of >= 20 REST endpoints** documented in OpenAPI 3.1; `/catalog` emits valid `schema.org/PaymentService` JSON-LD; **100% of private APIs** emit `X-Robots-Tag: noindex, nofollow`. | Automated OpenAPI schema validator test and HTTP header security/SEO assertions. |

---

## 8. Planned REST API Contract (28 Endpoints — Exceeding Section 3.4 Minimum of 20)

| # | Method & Semantic Path | Module | RBAC Roles | Idempotent / SEO Header | Mapped US / FR |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `POST /api/v1/accounts/register` | `accounts_wallet` | Public | `noindex` | US-01 (FR-1) |
| 2 | `POST /api/v1/auth/login` | `accounts_wallet` | Public | `noindex` | US-32 (FR-32) |
| 3 | `POST /api/v1/auth/refresh` | `accounts_wallet` | Authenticated | `noindex` | US-32 (FR-32) |
| 4 | `PATCH /api/v1/accounts/{id}/verify` | `accounts_wallet` | `SUPPORT`, `ADMIN` | `noindex` | US-02 (FR-2) |
| 5 | `GET /api/v1/wallets/{wallet_id}` | `accounts_wallet` | Owner / `SUPPORT` | `noindex` | US-03 (FR-3) |
| 6 | `GET /api/v1/wallets/{wallet_id}/transactions` | `accounts_wallet` | Owner / `SUPPORT` | `noindex` | US-03, US-05 |
| 7 | `POST /api/v1/wallets/{wallet_id}/topups` | `accounts_wallet` | `CUSTOMER`, `AGENT` | `Idempotency-Key` + `noindex` | US-04 (FR-4) |
| 8 | `GET /api/v1/agents/{agent_id}/commissions` & `POST /api/v1/admin/agents` | `accounts_wallet` | `AGENT` / `ADMIN` | `noindex` | US-17, US-37 |
| 9 | `GET /catalog` & `GET /sitemap.xml` | `biller_catalog` | Public | **SEO JSON-LD + Cache** | US-07, US-39 |
| 10 | `GET /api/v1/billers` | `biller_catalog` | Authenticated | `Cache-Control` | US-07 (FR-7) |
| 11 | `POST /api/v1/admin/billers` | `biller_catalog` | `ADMIN` | `noindex` | US-06 (FR-6) |
| 12 | `PATCH /api/v1/admin/billers/{code}` | `biller_catalog` | `ADMIN` | `noindex` | US-06, US-31 |
| 13 | `POST /api/v1/bills/inquire` | `payment_processing` | `CUSTOMER`, `AGENT` | `noindex` | US-08 (FR-8) |
| 14 | `POST /api/v1/payments` | `payment_processing` | `CUSTOMER`, `AGENT` | **`Idempotency-Key`** + `noindex` | US-09..13, 18, 19, 29 |
| 15 | `GET /api/v1/payments/{reference}` | `payment_processing` | Owner | `noindex` | US-09, US-13 |
| 16 | `POST /api/v1/payments/{id}/refund-requests` | `payment_processing` | `CUSTOMER` | `Idempotency-Key` + `noindex` | US-27 (FR-27) |
| 17 | `POST /api/v1/callbacks/topupnet` | `biller_integration` | Biller Webhook (Signed) | Duplicate-Safe + `noindex` | US-14 (FR-14) |
| 18 | `POST /api/v1/admin/batch/netco/export` | `biller_integration` | `ADMIN` / Scheduler | `noindex` | US-30 (FR-30) |
| 19 | `POST /api/v1/admin/batch/netco/ingest` | `biller_integration` | `ADMIN` / Scheduler | `noindex` | US-30 (FR-30) |
| 20 | `GET /api/v1/support/payments/{reference}` | `payment_processing` | `SUPPORT`, `ADMIN` | `noindex` | US-20 (FR-20) |
| 21 | `POST /api/v1/support/accounts/{id}/block` | `accounts_wallet` | `SUPPORT`, `ADMIN` | `noindex` | US-21 (FR-21) |
| 22 | `POST /api/v1/support/accounts/{id}/unblock` | `accounts_wallet` | `SUPPORT`, `ADMIN` | `noindex` | US-21 (FR-21) |
| 23 | `POST /api/v1/support/refund-requests/{id}/approve` | `payment_processing` | `SUPPORT`, `ADMIN` | `Idempotency-Key` + `noindex` | US-27 (FR-27) |
| 24 | `PUT /api/v1/admin/config/business-rules` | `fees_commissions` | `ADMIN` | `noindex` | US-24, US-36 |
| 25 | `POST /api/v1/admin/reconciliation/run` | `reconciliation` | `ADMIN` / Scheduler | `noindex` | US-26 (FR-26) |
| 26 | `PATCH /api/v1/support/reconciliation/discrepancies/{id}` | `reconciliation` | `SUPPORT`, `ADMIN` | `noindex` | US-38 (FR-38) |
| 27 | `GET /api/v1/admin/reports/daily-totals` & `/audit-logs` & `/audit/ledger-integrity` | `payment_processing` | `ADMIN` / Auditor | `noindex` | US-25, US-28, US-34 |
| 28 | `GET /health` & `GET /health/billers` | Observability | Public / DevOps | Monitoring Probe | US-33, US-35 |

---

## 9. Hard Cases Verification & Cross-Artifact Traceability Matrix (Section 2.7)

| Hard Case # | Situation (Section 2.7) | Mapped User Stories | Design Patterns Applied | Mermaid Diagrams Covering Flow |
| :--- | :--- | :--- | :--- | :--- |
| **#1** | Mobile app sends same payment twice (slow network) | US-10 (FR-10) | Idempotency Middleware (`idempotency_keys` SHA-256) | `sequence_pay_bill.mmd`, `er_diagram.mmd` |
| **#2** | ElectroCo takes 12 seconds to answer (>10s timeout) | US-13 (FR-13), US-26 | State Pattern (`UnknownState`) + Command (`RequeryUnknownPaymentCommand`) | `sequence_refund_failed_payment.mmd`, `state_diagram_payment_lifecycle.mmd` |
| **#3** | AquaCo refuses with SOAP error code | US-12 (FR-12), US-22 | Adapter (`AquaCoSoapAdapter`) + State (`Failed -> Refunded`) + Observer | `sequence_refund_failed_payment.mmd`, `state_diagram_payment_lifecycle.mmd` |
| **#4** | Two simultaneous payments from one wallet, funds cover only one | US-05, US-29 | Unit of Work + DB Pessimistic Lock (`SELECT ... FOR UPDATE`) | `sequence_pay_bill.mmd`, `architecture_clean_monitoring.mmd` |
| **#5** | SMS provider down when payment completes | US-22, US-23 | Observer (`SMSNotificationObserver`) + Command (`RetryNotificationCommand`) | `class_diagram.mmd`, `sequence_pay_bill.mmd` |
| **#6** | TopUpNet calls callback twice with `"success"` | US-14 (FR-14) | Adapter (`TopUpNetAsyncAdapter`) + State Pattern Finality Guard | `class_diagram.mmd`, `state_diagram_payment_lifecycle.mmd` |
| **#7** | Nightly settlement file lists payment PayLink has as `Failed` | US-26, US-38 | `ReconciliationService` -> `reconciliation_discrepancies` | `use_case_diagram.mmd`, `er_diagram.mmd` |
| **#8** | New biller added (or ElectroCo v2 upgrade) | US-15, US-31 | Adapter + Factory (`BillerAdapterFactory`) + ISP Ports | `class_diagram.mmd`, `architecture_clean_monitoring.mmd` |

---

## 10. Ambiguities Found, Questions Asked by AI & Binding Engineering Decisions (8 Resolved Ambiguities)

| # | Ambiguity / Question Raised | Options Considered | Binding Engineering Decision & Rationale |
| :--- | :--- | :--- | :--- |
| **1** | **Do `FundsHeld` or `Unknown` payments count toward the daily payment limit (5k / 30k EGP)?** | A: Only `Completed`.<br>B: Both `Completed` and active held in-flight payments. | **Decision: B.** Prevents a `BASIC` user from bypassing the 5,000 EGP cap via parallel slow-biller calls. Released/Refunded holds immediately restore daily quota. |
| **2** | **Do rejected/failed attempts count toward the 60-second velocity limit (>5 payments)?** | A: Only completed payments.<br>B: Every initiated payment attempt within 60s. | **Decision: B.** Stops automated credential-stuffing and wallet-draining bots on the 6th rapid request even if earlier attempts failed. |
| **3** | **What commission does an agent earn during a zero-fee promotion?** | A: 40% of normal fee.<br>B: Strictly `40% * actual_service_fee = 0.00 EGP`. | **Decision: B (with audit log).** Matches Section 2.6 literally while recording a `0.00 EGP` commission audit row referencing the active promotion. |
| **4** | **Do single (5–10,000 EGP) and daily limits apply to bill amount or bill + service fee?** | A: Total amount.<br>B: Bill amount for limits; total amount (`bill + fee`) for wallet balance hold. | **Decision: B.** Matches Biller Catalog min/max semantics while ensuring wallet holds always cover both bill and service fee. |
| **5** | **How does `AquaCo` reject payments "above the bill amount" (Section 2.4)?** | A: Disallow custom amounts.<br>B: Allow explicit `amount` defaulting to inquired bill; AquaCo rejects `paid > due`. | **Decision: B.** Enables deterministic testing of AquaCo's `ERR_AMOUNT_EXCEEDS_BILL` SOAP refusal and automatic hold release (Hard Case #3). |
| **6** | **What if `TopUpNet` sends a late `"success"` callback after reconciliation already marked an `Unknown` payment `Refunded`?** | A: Re-debit wallet.<br>B: Reject illegal FSM transition (`Refunded` is final) and log discrepancy alert. | **Decision: B.** Preserves Section 2.5 finality without forcing a wallet negative; logs `LATE_CALLBACK_ON_FINAL` in `reconciliation_discrepancies` for support/finance. |
| **7** | **What is the boundary rule for Internet tiered fee ("2 EGP up to 200 EGP, 4 EGP above")?** | A: `< 200` is 2 EGP.<br>B: `<= 200.00` is `2.00 EGP`; `> 200.00` (`200.01+`) is `4.00 EGP`. | **Decision: B.** "Up to 200 EGP" is financially inclusive (`Decimal("200.00")` -> `Decimal("2.00")`). |
| **8** | **How are post-completion customer refunds (FR-27) modeled if `Completed` is a final state (Section 2.5)?** | A: Mutate `Completed -> Refunded`.<br>B: Keep `Payment.status = Completed` immutable; post compensating `DISPUTE_REFUND` ledger entry via `refund_requests`. | **Decision: B.** Eliminates contradiction between FR-11 (Section 2.5 finality) and FR-27 while providing full support approval traceability in `refund_requests` and `audit_logs`. |

