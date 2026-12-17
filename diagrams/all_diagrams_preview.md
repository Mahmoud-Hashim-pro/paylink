# PayLink — Phase 1 Complete Diagrams Pack (Visual Review — No Code)

> [!NOTE]
> **All 8 Consolidated Diagrams:** Saved as standalone Mermaid (`.mmd`) source files inside [`diagrams/`](./), paired with [`phase-1/`](../phase-1/) (SRS, DevOps foundation, Phase 1 PDFs), [`phase-2/`](../phase-2/) (Final Report, quality metrics, patterns, demo script, prompt log), and [`docs/adr/`](../docs/adr/) (3 ADRs).

---

## Diagram 1: Clean Architecture, End-to-End Security, Monitoring & SEO Blueprint
*Source file: `diagrams/architecture_clean_monitoring.mmd`*

```mermaid
flowchart TB
    subgraph Clients["External Clients & Discovery Layer"]
        MobileApp["Mobile App (Customer)"]
        AgentPOS["Agent POS Terminal"]
        AdminPortal["Admin / Support Portal"]
        SearchBot["Search Engines & API Directories"]
    end

    subgraph SecurityEdge["Edge Security, SEO & Observability Gateway"]
        TLS["TLS 1.3 End-to-End Encryption & JWT / RBAC Guard"]
        CorrID["X-Correlation-ID & Request Tracing Middleware"]
        IdemMW["Idempotency-Key Guard (SHA-256 Request Fingerprinting)"]
        SEOMW["SEO & Semantic API Layer (OpenAPI 3.1, JSON-LD Catalog, X-Robots-Tag noindex on Private Routes)"]
    end

    subgraph Presentation["1. Presentation Layer (FastAPI Routers — Thin Controllers)"]
        PublicRoutes["Public Biller Catalog & Docs (/catalog, /docs, /sitemap.xml)"]
        WalletRoutes["Accounts & Wallet API (/api/v1/accounts, /api/v1/wallets)"]
        PaymentRoutes["Bill Inquiry & Payment API (/api/v1/bills, /api/v1/payments)"]
        WebhookRoutes["Async Biller Callbacks (/api/v1/callbacks/topupnet)"]
        AdminRoutes["Support, Admin & Reconciliation API (/api/v1/support, /api/v1/admin)"]
    end

    subgraph Application["2. Application Layer (Use Cases & Transaction Orchestration)"]
        UC_Pay["PayBillUseCase (Section 2.2 Orchestrator)"]
        UC_Inq["InquireBillUseCase"]
        UC_Refund["RefundFailedPaymentUseCase"]
        UC_Recon["RunNightlyReconciliationUseCase"]
        UOW["Atomic Unit of Work (ACID + Row Lock SELECT FOR UPDATE)"]
    end

    subgraph Domain["3. Core Domain Layer (Pure Business Rules — Zero Framework Dependencies)"]
        subgraph ModAccounts["Accounts & Wallet Module"]
            DomWallet["Wallet & Append-Only LedgerEntry (Exact Decimal)"]
            DomHold["PaymentHold (Available vs Held)"]
        end
        subgraph ModPayment["Payment Processing Module"]
            DomState["State Pattern: Payment Lifecycle FSM (8 States)"]
        end
        subgraph ModFraud["Fraud Checks Module"]
            DomFraud["Chain of Responsibility: Blocked -> SingleLimit -> DailyLimit -> Velocity"]
        end
        subgraph ModFees["Fees & Commissions Module"]
            DomFees["Strategy + Decorator: Fixed / PctMin / Tiered / PromoZero + 40% Commission"]
        end
        subgraph ModPorts["Abstract Domain Ports (Dependency Inversion Principle)"]
            PortBiller["IBillerPaymentPort / IBillerInquiryPort / IBillerSettlementPort"]
            PortRepo["IWalletRepository / IPaymentRepository / IAuditRepository"]
            PortEvent["IDomainEventBus (Observer Subject)"]
            PortCmd["IRetryCommandQueue (Command Pattern)"]
        end
    end

    subgraph Infrastructure["4. Infrastructure & Adapters Layer"]
        subgraph ModIntegration["Biller Integration Module (Adapter + Factory)"]
            Factory["BillerAdapterFactory (Config-Driven Version Routing)"]
            AdElectro["ElectroCoAdapter (REST/JSON v1 & Signed Piaster v2)"]
            AdAqua["AquaCoAdapter (SOAP/XML, 2-4s Latency, Overpay Guard)"]
            AdTopUp["TopUpNetAdapter (Async REST + Webhook Dedup)"]
            AdNetCo["NetCoAdapter (Daily Batch CSV Upload/Result)"]
        end
        subgraph ModNotify["Notifications Module (Observer + Command Retry)"]
            ObsSMS["SMSObserver (3 Retries -> UNDELIVERED)"]
            ObsPush["PushObserver (3 Retries -> UNDELIVERED)"]
            ObsEmail["EmailObserver (3 Retries -> UNDELIVERED)"]
        end
        subgraph Monitoring["End-to-End Transaction Monitoring & Persistence"]
            PG[("PostgreSQL 16 (17 Tables, NUMERIC(14,2) Exact Decimal)")]
            AuditSink["Immutable AuditLog & PaymentStateTransitions"]
            HealthMon["Deep Health Checks, Structured JSON Logs & Metrics"]
        end
    end

    MobileApp --> TLS
    AgentPOS --> TLS
    AdminPortal --> TLS
    SearchBot --> SEOMW

    TLS --> CorrID --> IdemMW --> Presentation
    SEOMW --> PublicRoutes

    WalletRoutes --> Application
    PaymentRoutes --> Application
    WebhookRoutes --> Application
    AdminRoutes --> Application
    PublicRoutes --> Application

    UC_Pay --> UOW
    UC_Inq --> UOW
    UC_Refund --> UOW
    UC_Recon --> UOW

    UOW --> Domain
    Application --> PortBiller
    Application --> PortRepo
    Application --> PortEvent
    Application --> PortCmd

    Factory -. creates .-> AdElectro
    Factory -. creates .-> AdAqua
    Factory -. creates .-> AdTopUp
    Factory -. creates .-> AdNetCo

    AdElectro -. implements .-> PortBiller
    AdAqua -. implements .-> PortBiller
    AdTopUp -. implements .-> PortBiller
    AdNetCo -. implements .-> PortBiller

    PortEvent -. notifies .-> ObsSMS
    PortEvent -. notifies .-> ObsPush
    PortEvent -. notifies .-> ObsEmail
    PortEvent -. records .-> AuditSink

    PortRepo -. implemented by .-> PG
    CorrID -. streams trace .-> HealthMon
    AuditSink --> PG
```

---

## Diagram 2: Use-Case Diagram (All 8 Modules & FR-1 to FR-28)
*Source file: `diagrams/use_case_diagram.mmd`*

```mermaid
flowchart LR
    subgraph PrimaryActors["Primary Actors"]
        Customer["Customer (Basic / Verified)"]
        Agent["Retail Agent (POS Terminal)"]
        Support["Support Employee"]
        Admin["System Administrator"]
        Finance["Finance / Compliance Auditor"]
    end

    subgraph SystemBoundary["PayLink Backend Platform (8 Modules — 28 Functional Requirements)"]
        subgraph M1["1. Accounts & Wallet Module"]
            UC1["UC-01: Register Basic Account (FR-1)"]
            UC2["UC-02: Upgrade Account to Verified KYC (FR-2)"]
            UC3["UC-03: View Available & Held Balance + Ledger History (FR-3, FR-5)"]
            UC4["UC-04: Top Up Wallet via Card or Agent Cash (FR-4)"]
            UC5["UC-05: Block / Unblock Account (FR-21)"]
        end

        subgraph M2["2. Biller Catalog Module"]
            UC6["UC-06: Browse Active Billers & Input Field Specs (FR-7)"]
            UC7["UC-07: Add, Edit & Disable Billers and Services (FR-6)"]
        end

        subgraph M3["3. Fees & Commissions Module"]
            UC8["UC-08: Calculate Service Fee & Promo Waiver (FR-16)"]
            UC9["UC-09: Credit 40% Agent Commission on Completion (FR-17)"]
            UC10["UC-10: Update Fees, Promos & Limits at Runtime (FR-24)"]
        end

        subgraph M4["4. Fraud Checks Module"]
            UC11["UC-11: Validate Blocked Status, Single & Daily Limits (FR-18)"]
            UC12["UC-12: Enforce 60s Velocity Rule & 10m Auto-Block (FR-19)"]
        end

        subgraph M5["5. Payment Processing Module"]
            UC13["UC-13: Run Bill Inquiry with Fee & Total Breakdown (FR-8)"]
            UC14["UC-14: Pay Utility Bill from Wallet with Idempotency (FR-9, FR-10, FR-11, FR-12)"]
            UC15["UC-15: Pay Bill on Behalf of Customer via Agent (FR-17)"]
            UC16["UC-16: Auto-Release Hold & Refund Failed Payment (FR-12)"]
            UC17["UC-17: Request & Approve Post-Completion Refund (FR-27)"]
            UC18["UC-18: Search Payment Reference & Full Lifecycle Audit (FR-20, FR-25)"]
            UC19["UC-19: View Daily Totals & Biller Failure Analytics (FR-28)"]
        end

        subgraph M6["6. Biller Integration Module"]
            UC20["UC-20: Dispatch Payment via Protocol Adapter (FR-15)"]
            UC21["UC-21: Re-query Unknown Payment at 1m, 5m, 15m (FR-13)"]
            UC22["UC-22: Receive & Deduplicate Async Webhook Callback (FR-14)"]
        end

        subgraph M7["7. Notifications Module"]
            UC23["UC-23: Send SMS & Push Receipts with 3-Retry Policy (FR-22, FR-23)"]
        end

        subgraph M8["8. Reconciliation Module"]
            UC24["UC-24: Ingest Nightly Settlement File & Flag Discrepancies (FR-26)"]
        end
    end

    subgraph SecondaryActors["External Systems & Schedulers"]
        ElectroCo["ElectroCo (REST/JSON v1 & v2)"]
        AquaCo["AquaCo (SOAP/XML)"]
        TopUpNet["TopUpNet (Async REST + Callback)"]
        NetCo["NetCo (Daily Batch CSV)"]
        NotifGW["SMS / Push / Email Gateway"]
        Scheduler["Retry & Nightly Cron Scheduler"]
    end

    Customer --> UC1
    Customer --> UC3
    Customer --> UC4
    Customer --> UC6
    Customer --> UC13
    Customer --> UC14
    Customer --> UC17

    Agent --> UC3
    Agent --> UC4
    Agent --> UC13
    Agent --> UC15

    Support --> UC2
    Support --> UC5
    Support --> UC17
    Support --> UC18

    Admin --> UC2
    Admin --> UC7
    Admin --> UC10
    Admin --> UC19

    Finance --> UC18
    Finance --> UC24

    UC13 -. includes .-> UC8
    UC13 -. includes .-> UC20
    UC14 -. includes .-> UC8
    UC14 -. includes .-> UC11
    UC14 -. includes .-> UC12
    UC14 -. includes .-> UC20
    UC14 -. includes .-> UC23
    UC15 -. includes .-> UC14
    UC15 -. extends on completion .-> UC9
    UC20 -. extends on refusal .-> UC16
    UC20 -. extends on 10s timeout .-> UC21
    UC16 -. includes .-> UC23

    UC20 --> ElectroCo
    UC20 --> AquaCo
    UC20 --> TopUpNet
    UC20 --> NetCo
    TopUpNet --> UC22
    UC23 --> NotifGW
    Scheduler --> UC21
    Scheduler --> UC24
    ElectroCo --> UC24
    AquaCo --> UC24
    NetCo --> UC24
```

---

## Diagram 3: Domain & Design Patterns Class Diagram (SOLID + 7 GoF Patterns)
*Source file: `diagrams/class_diagram.mmd`*

```mermaid
classDiagram
    direction TB

    %% ==========================================================
    %% 1. ACCOUNTS & WALLET DOMAIN (Immutable Ledger Accounting)
    %% ==========================================================
    class User {
        +UUID id
        +String nationalId
        +String fullName
        +String phoneNumber
        +UserRole role
        +AccountStatus status
        +VerificationLevel verificationLevel
        +DateTime blockedUntil
        +isBlocked(now) Boolean
        +dailyLimit(config) Decimal
    }

    class AgentProfile {
        +UUID userId
        +String terminalId
        +String shopName
        +Boolean isActive
    }

    class Wallet {
        +UUID id
        +UUID userId
        +String currency
        +Integer lockVersion
        +computeAvailableBalance(entries) Decimal
        +computeHeldBalance(entries) Decimal
        +placeHold(amount, paymentId) PaymentHold
        +captureHold(holdId) LedgerEntry
        +releaseHold(holdId) LedgerEntry
    }

    class LedgerEntry {
        +UUID id
        +UUID walletId
        +LedgerBucket bucket
        +LedgerEntryType entryType
        +Decimal amount
        +String referenceId
        +String correlationId
        +DateTime createdAt
    }

    class PaymentHold {
        +UUID id
        +UUID walletId
        +UUID paymentId
        +Decimal amount
        +HoldStatus status
        +DateTime createdAt
        +DateTime resolvedAt
    }

    User "1" o-- "0..1" AgentProfile : has terminal
    User "1" *-- "1" Wallet : owns
    Wallet "1" *-- "0..*" LedgerEntry : append-only ledger
    Wallet "1" *-- "0..*" PaymentHold : tracks active holds

    %% ==========================================================
    %% 2. BILLER CATALOG & CONFIGURATION
    %% ==========================================================
    class Biller {
        +UUID id
        +String code
        +String name
        +BillerCategory category
        +String protocolType
        +String apiVersion
        +Boolean isActive
    }

    class BillerService {
        +UUID id
        +UUID billerId
        +String serviceCode
        +Decimal minAmount
        +Decimal maxAmount
        +Map requiredInputSchema
        +Boolean isActive
    }

    Biller "1" *-- "1..*" BillerService : offers

    %% ==========================================================
    %% 3. PAYMENT PROCESSING & PATTERN #1: STATE PATTERN
    %% ==========================================================
    class Payment {
        +UUID id
        +String referenceNumber
        +String idempotencyKey
        +UUID customerId
        +UUID agentId
        +UUID billerServiceId
        +Decimal billAmount
        +Decimal serviceFee
        +Decimal totalAmount
        +Decimal agentCommission
        +IPaymentState currentState
        +String billerReference
        +Integer retryCount
        +holdFunds()
        +reject(reason)
        +markSentToBiller()
        +confirmCompleted(billerRef)
        +markFailed(reason)
        +markTimeoutUnknown()
        +markRefunded()
    }

    class IPaymentState {
        <<interface>>
        +stateName() String
        +isFinal() Boolean
        +holdFunds(payment)
        +reject(payment, reason)
        +sendToBiller(payment)
        +confirm(payment, billerRef)
        +fail(payment, reason)
        +timeout(payment)
        +refund(payment)
    }

    class InitiatedState {
        +holdFunds(payment)
        +reject(payment, reason)
    }

    class FundsHeldState {
        +sendToBiller(payment)
    }

    class SentToBillerState {
        +confirm(payment, billerRef)
        +fail(payment, reason)
        +timeout(payment)
    }

    class UnknownState {
        +confirm(payment, billerRef)
        +fail(payment, reason)
    }

    class FailedState {
        +refund(payment)
    }

    class CompletedState {
        +isFinal() Boolean
    }

    class RejectedState {
        +isFinal() Boolean
    }

    class RefundedState {
        +isFinal() Boolean
    }

    Payment "1" *-- "1" IPaymentState : delegates lifecycle
    IPaymentState <|.. InitiatedState
    IPaymentState <|.. FundsHeldState
    IPaymentState <|.. SentToBillerState
    IPaymentState <|.. UnknownState
    IPaymentState <|.. FailedState
    IPaymentState <|.. CompletedState
    IPaymentState <|.. RejectedState
    IPaymentState <|.. RefundedState

    %% ==========================================================
    %% 4. APPLICATION USE CASE (Clean Architecture Coordinator)
    %% ==========================================================
    class PayBillUseCase {
        -FraudCheckHandler fraudChain
        -IFeeStrategy feeResolver
        -BillerAdapterFactory adapterFactory
        -IDomainEventBus eventBus
        +execute(cmd, correlationId) PaymentReceipt
    }

    PayBillUseCase ..> Payment : orchestrates
    PayBillUseCase ..> Wallet : locks & updates via UoW

    %% ==========================================================
    %% 5. PATTERN #2 (ADAPTER) & PATTERN #3 (FACTORY) — ISP Ports
    %% ==========================================================
    class IBillerPaymentPort {
        <<interface>>
        +payBill(request) BillerPaymentResponse
        +queryStatus(paymentRef) BillerPaymentResponse
    }

    class IBillerInquiryPort {
        <<interface>>
        +inquireBill(customerInput) BillInquiryResponse
    }

    class IBillerSettlementPort {
        <<interface>>
        +exportDailyCsv(payments) String
    }

    class IBillerWebhookPort {
        <<interface>>
        +verifyAndParseCallback(rawBody, signature, timestamp, payload) CallbackEvent
    }

    class BillerAdapterFactory {
        +getPaymentAdapter(billerCode, version) IBillerPaymentPort
        +getInquiryAdapter(billerCode, version) IBillerInquiryPort
        +getWebhookAdapter(billerCode, version) IBillerWebhookPort
        +getSettlementAdapter(billerCode, version) IBillerSettlementPort
    }

    class ElectroCoAdapter {
        +inquireBill(input) BillInquiryResponse
        +payBill(request) BillerPaymentResponse
        +queryStatus(ref) BillerPaymentResponse
    }

    class AquaCoSoapAdapter {
        +inquireBill(input) BillInquiryResponse
        +payBill(request) BillerPaymentResponse
        +queryStatus(ref) BillerPaymentResponse
    }

    class TopUpNetAsyncAdapter {
        +inquireBill(input) BillInquiryResponse
        +payBill(request) BillerPaymentResponse
        +queryStatus(ref) BillerPaymentResponse
        +parseCallback(payload) CallbackEvent
    }

    class NetCoBatchCsvAdapter {
        +payBill(request) BillerPaymentResponse
        +queryStatus(ref) BillerPaymentResponse
        +exportDailyCsv(payments) String
    }

    PayBillUseCase --> BillerAdapterFactory : resolves adapter
    BillerAdapterFactory ..> IBillerPaymentPort : returns
    IBillerPaymentPort <|.. ElectroCoAdapter
    IBillerInquiryPort <|.. ElectroCoAdapter
    IBillerPaymentPort <|.. AquaCoSoapAdapter
    IBillerInquiryPort <|.. AquaCoSoapAdapter
    IBillerPaymentPort <|.. TopUpNetAsyncAdapter
    IBillerInquiryPort <|.. TopUpNetAsyncAdapter
    IBillerWebhookPort <|.. TopUpNetAsyncAdapter
    IBillerPaymentPort <|.. NetCoBatchCsvAdapter
    IBillerSettlementPort <|.. NetCoBatchCsvAdapter

    %% ==========================================================
    %% 6. PATTERN #4 (STRATEGY) & PATTERN #5 (DECORATOR) — FEES
    %% ==========================================================
    class IFeeStrategy {
        <<interface>>
        +calculate(billAmount, context) Decimal
    }

    class FixedFeeStrategy {
        -Decimal fixedFee
        +calculate(billAmount, context) Decimal
    }

    class PercentageWithMinFeeStrategy {
        -Decimal rate
        -Decimal minFee
        +calculate(billAmount, context) Decimal
    }

    class TieredFeeStrategy {
        -Decimal threshold
        -Decimal lowFee
        -Decimal highFee
        +calculate(billAmount, context) Decimal
    }

    class FeeDecorator {
        <<abstract>>
        -IFeeStrategy wrapped
        +calculate(billAmount, context) Decimal
    }

    class FeeCapDecorator {
        -Decimal maxFee
        +calculate(billAmount, context) Decimal
    }

    class PromotionalZeroFeeDecorator {
        -String promoBillerCode
        -DateTime startDate
        -DateTime endDate
        +calculate(billAmount, context) Decimal
    }

    class CommissionCalculator {
        -Decimal commissionRate
        +calculateAgentCommission(serviceFee) Decimal
    }

    PayBillUseCase --> IFeeStrategy : computes server-side fee
    PayBillUseCase --> CommissionCalculator : computes 40% share
    IFeeStrategy <|.. FixedFeeStrategy
    IFeeStrategy <|.. PercentageWithMinFeeStrategy
    IFeeStrategy <|.. TieredFeeStrategy
    IFeeStrategy <|.. FeeDecorator
    FeeDecorator o-- IFeeStrategy : wraps
    FeeDecorator <|-- FeeCapDecorator
    FeeDecorator <|-- PromotionalZeroFeeDecorator

    %% ==========================================================
    %% 7. PATTERN #6 (CHAIN OF RESPONSIBILITY) — FRAUD CHECKS
    %% ==========================================================
    class FraudCheckHandler {
        <<abstract>>
        -FraudCheckHandler next
        +setNext(handler) FraudCheckHandler
        +handle(context) FraudCheckResult
        #evaluate(context) FraudCheckResult
    }

    class BlockedAccountRule {
        #evaluate(context) FraudCheckResult
    }

    class SingleLimitRule {
        #evaluate(context) FraudCheckResult
    }

    class DailyLimitRule {
        #evaluate(context) FraudCheckResult
    }

    class VelocityWindowRule {
        #evaluate(context) FraudCheckResult
    }

    PayBillUseCase --> FraudCheckHandler : runs risk pipeline
    FraudCheckHandler <|-- BlockedAccountRule
    FraudCheckHandler <|-- SingleLimitRule
    FraudCheckHandler <|-- DailyLimitRule
    FraudCheckHandler <|-- VelocityWindowRule
    FraudCheckHandler o-- "0..1" FraudCheckHandler : next

    %% ==========================================================
    %% 8. PATTERN #7 (OBSERVER + COMMAND) — NOTIFICATIONS & RETRIES
    %% ==========================================================
    class IDomainEventBus {
        <<interface>>
        +subscribe(observer)
        +publish(event)
    }

    class IPaymentEventObserver {
        <<interface>>
        +onEvent(event)
    }

    class SMSNotificationObserver {
        +onEvent(event)
    }

    class PushNotificationObserver {
        +onEvent(event)
    }

    class AuditTrailObserver {
        +onEvent(event)
    }

    class ICommand {
        <<interface>>
        +execute() TResult
    }

    class CommandInvoker {
        -Integer executedCount
        +dispatch(command) TResult
    }

    class IRetryCommand {
        <<interface>>
        +execute() RetryOutcome
        +maxAttempts() Integer
    }

    class RequeryUnknownPaymentCommand {
        +String paymentReference
        +Integer currentRetryCount
        +execute() BillerPaymentResponse
    }

    class RetryNotificationCommand {
        +UUID notificationId
        +Integer attemptNumber
        +execute() RetryOutcome
    }

    PayBillUseCase --> IDomainEventBus : publishes events
    IDomainEventBus o-- "0..*" IPaymentEventObserver : notifies
    IPaymentEventObserver <|.. SMSNotificationObserver
    IPaymentEventObserver <|.. PushNotificationObserver
    IPaymentEventObserver <|.. AuditTrailObserver
    ICommand <|.. IRetryCommand
    ICommand <|.. RequeryUnknownPaymentCommand
    IRetryCommand <|.. RetryNotificationCommand
    CommandInvoker ..> ICommand : dispatches
    SMSNotificationObserver ..> RetryNotificationCommand : enqueues on failure
    PushNotificationObserver ..> RetryNotificationCommand : enqueues on failure

    %% ==========================================================
    %% 9. RECONCILIATION MODULE
    %% ==========================================================
    class ReconciliationService {
        +processSettlementFile(billerId, csvStream) ReconciliationReport
    }

    class ReconciliationReport {
        +UUID batchId
        +Date settlementDate
        +Integer matchedCount
        +Integer resolvedUnknownCount
        +Integer discrepancyCount
    }

    ReconciliationService ..> ReconciliationReport : produces
    ReconciliationService ..> Payment : resolves Unknown or flags mismatch
```

---

## Diagram 4: Sequence Diagram — "Pay a Bill" (Section 2.2)
*Source file: `diagrams/sequence_pay_bill.mmd`*

```mermaid
sequenceDiagram
    autonumber
    actor Sara as Customer (Sara) or Agent
    participant Edge as Security & Idempotency Middleware
    participant API as Payment API Controller
    participant UC as PayBillUseCase (Orchestrator)
    participant Fees as Fee Strategy + Decorator
    participant Fraud as Fraud Check Chain
    participant Wallet as Wallet & Ledger Service
    participant DB as PostgreSQL (ACID + Audit)
    participant Factory as BillerAdapterFactory
    participant Adapter as ElectroCoAdapter (REST/JSON)
    participant ElectroCo as ElectroCo Mock Server
    participant EventBus as Domain Event Bus (Observer)
    participant Notif as SMS & Push Observers

    Note over Sara,ElectroCo: Step 1-3: Authentication, Bill Inquiry & Server-Side Fee Quote
    Sara->>Edge: POST /api/v1/bills/inquire (JWT, meter="123456789", biller="ELECTROCO")
    Edge->>API: Verified JWT + X-Correlation-ID
    API->>UC: inquireBill(customerId, "ELECTROCO", meter="123456789")
    UC->>Factory: getInquiryAdapter("ELECTROCO")
    Factory-->>UC: ElectroCoAdapter
    UC->>Adapter: inquireBill(meter="123456789")
    Adapter->>ElectroCo: GET /bills/123456789
    ElectroCo-->>Adapter: 200 OK (amountDue="350.00" EGP)
    Adapter-->>UC: BillInquiryResponse(amount=Decimal("350.00"))
    UC->>Fees: calculate(Decimal("350.00"), context="ELECTROCO")
    Fees-->>UC: serviceFee=Decimal("2.50") (FixedFeeStrategy)
    UC-->>Sara: 200 OK (bill="350.00", fee="2.50", total="352.50", inquiryRef)

    Note over Sara,ElectroCo: Step 4: Payment Submission, Idempotency Check & Fraud Chain
    Sara->>Edge: POST /api/v1/payments (Idempotency-Key="pay-sara-001", meter="123456789", amount="350.00")
    Edge->>DB: Check idempotency_keys WHERE key="pay-sara-001"
    alt Duplicate Request (Hard Case #1)
        DB-->>Edge: Existing COMPLETED response snapshot
        Edge-->>Sara: 200 OK (Original Payment Receipt — Zero Duplicate Charge)
    else New Idempotency Key
        Edge->>DB: INSERT idempotency_keys (status="IN_PROGRESS", request_hash)
        Edge->>API: Forward command + X-Correlation-ID
        API->>UC: execute(PayBillCommand)
        UC->>Fees: Recompute authoritative fee server-side ("2.50") -> total="352.50"
        UC->>DB: INSERT payments (status="Initiated") & payment_state_transitions
        UC->>Fraud: handle(user, billAmount="350.00", now)
        Fraud->>DB: Verify not BLOCKED, single limit 5..10000, daily max 5000, velocity max 5 per 60s
        Fraud-->>UC: FraudCheckResult(PASSED)

        Note over UC,DB: Step 5: Atomic Pessimistic Lock & Two-Phase Hold (Hard Case #4 Guard)
        UC->>Wallet: placeHold(walletId, total="352.50", paymentId)
        Wallet->>DB: BEGIN TX -> SELECT * FROM wallets WHERE id=... FOR UPDATE
        Wallet->>DB: Compute SUM(ledger_entries) -> verify available at least 352.50
        Wallet->>DB: INSERT ledger_entries (AVAILABLE, HOLD_DEBIT, -352.50)
        Wallet->>DB: INSERT ledger_entries (HELD, HOLD_CREDIT, +352.50)
        Wallet->>DB: INSERT payment_holds (amount="352.50", status="ACTIVE")
        Wallet->>DB: UPDATE payments SET status="FundsHeld" & INSERT transition + audit_log
        Wallet->>DB: COMMIT TX
        Wallet-->>UC: HoldReserved(holdId)

        Note over UC,ElectroCo: Step 6: Invoke Biller via Adapter (Strict 10s Timeout)
        UC->>DB: Transition FundsHeld -> SentToBiller & INSERT transition
        UC->>Factory: getPaymentAdapter("ELECTROCO", activeVersion)
        Factory-->>UC: ElectroCoAdapter
        UC->>Adapter: payBill(reference="PAY-2026-001", meter="123456789", amount="350.00", timeout=10s)
        Adapter->>ElectroCo: POST /payments (uniqueRef="PAY-2026-001")
        ElectroCo-->>Adapter: 200 OK (status="PAID", billerRef="ELEC-99421")
        Adapter-->>UC: BillerPaymentResponse(CONFIRMED, billerRef="ELEC-99421")

        Note over UC,DB: Step 7: Finalize Charge, Credit Fee Income & Agent Commission
        UC->>Wallet: captureHoldAndSettle(holdId, bill="350.00", fee="2.50", agentId)
        Wallet->>DB: BEGIN TX -> UPDATE payment_holds SET status="CAPTURED"
        Wallet->>DB: INSERT ledger_entries (HELD, CAPTURE_HOLD, -352.50)
        Wallet->>DB: INSERT ledger_entries (PAYLINK_REVENUE, CREDIT_FEE, +2.50 or net +1.50)
        opt Agent Assisted Payment (FR-17)
            Wallet->>DB: INSERT ledger_entries (AGENT_WALLET, CREDIT_COMMISSION, +1.00 [40%])
        end
        Wallet->>DB: Transition SentToBiller -> Completed & INSERT transition + audit_log
        Wallet->>DB: UPDATE idempotency_keys SET status="COMPLETED", response_snapshot
        Wallet->>DB: COMMIT TX
        Wallet-->>UC: SettlementComplete()

        Note over UC,Notif: Step 8: Decoupled Notifications (Hard Case #5 Safe)
        UC->>EventBus: publish(PaymentCompletedEvent(ref="PAY-2026-001", total="352.50"))
        EventBus-->>Notif: Dispatch SMS & Push Templates Async (Up to 3 Retries on Failure)
        Notif->>DB: INSERT notifications (channel="SMS" & "PUSH", status="SENT" or retry queue)

        UC-->>API: PaymentReceipt(status="Completed", ref="PAY-2026-001", billerRef="ELEC-99421")
        API-->>Sara: 200 OK (Receipt + Updated Available/Held Balances)
    end
```

---

## Diagram 5: Sequence Diagram — "Refund a Failed Payment"
*Source file: `diagrams/sequence_refund_failed_payment.mmd`*

```mermaid
sequenceDiagram
    autonumber
    actor Customer as Customer
    participant UC as PayBill / Refund Use Case
    participant Wallet as Wallet & Ledger Service
    participant DB as PostgreSQL (ACID + Audit)
    participant Adapter as Biller Adapter (AquaCo / ElectroCo)
    participant Biller as External Biller Server
    participant Scheduler as Retry & Reconciliation Engine
    participant EventBus as Domain Event Bus (Observer)
    participant Notif as SMS & Push Observers

    Note over Customer,Biller: Precondition: Funds (352.50 EGP) Are Already Held (State = FundsHeld -> SentToBiller)

    alt Path A: Immediate Biller Refusal (e.g., AquaCo SOAP Fault — Hard Case #3)
        UC->>Adapter: payBill(ref="PAY-404", amount="350.00", protocol="SOAP/XML")
        Adapter->>Biller: HTTP POST SOAP PayBillRequest
        Biller-->>Adapter: SOAP Fault (ERR_AMOUNT_EXCEEDS_BILL)
        Adapter-->>UC: BillerPaymentResponse(REFUSED, code="ERR_AMOUNT_EXCEEDS_BILL")

        UC->>DB: Transition SentToBiller -> Failed (reason="ERR_AMOUNT_EXCEEDS_BILL")
        UC->>DB: INSERT payment_state_transitions & audit_logs

        rect rgb(235, 248, 255)
            Note over UC,DB: Atomic Hold Release via Immutable Ledger Entries (FR-5 & FR-12)
            UC->>Wallet: releaseHold(holdId, paymentId="PAY-404", reason="BILLER_REFUSED")
            Wallet->>DB: BEGIN TX -> SELECT wallet FOR UPDATE
            Wallet->>DB: UPDATE payment_holds SET status="RELEASED", resolved_at=NOW()
            Wallet->>DB: INSERT ledger_entries (HELD, RELEASE_HOLD_DEBIT, -352.50)
            Wallet->>DB: INSERT ledger_entries (AVAILABLE, RELEASE_HOLD_CREDIT, +352.50)
            Wallet->>DB: Transition Failed -> Refunded & INSERT transition + audit_log
            Wallet->>DB: COMMIT TX
            Wallet-->>UC: HoldReleased(availableBalanceRestored=True)
        end

        UC->>EventBus: publish(PaymentFailedAndRefundedEvent(reason="Amount exceeds AquaCo bill"))
        EventBus-->>Notif: Send SMS & Push Failure Notice (3 Retries if Gateway Down)
        Notif->>DB: INSERT notifications (SMS & PUSH)
        UC-->>Customer: 422 / 200 Payment Status="Refunded" (Funds Released, Clear Reason)

    else Path B: Biller Timeout (exceeds 10s) to Unknown, Retries and Reconciliation Refund (Hard Case #2)
        UC->>Adapter: payBill(ref="PAY-504", amount="350.00", timeout=10s)
        Adapter->>Biller: POST /payments (ElectroCo takes 12s to respond)
        Adapter--xUC: TimeoutException at 10.0s

        UC->>DB: Transition SentToBiller -> Unknown & INSERT transition + audit_log
        Note over UC,DB: CRITICAL RULE (Section 2.5): NEVER refund automatically while Unknown! 352.50 EGP stays HELD.
        UC->>Scheduler: Enqueue RequeryUnknownPaymentCommand (+1m, +5m, +15m)
        UC-->>Customer: 202 Accepted (status="Unknown", Payment is being processed, funds held)

        loop Up to 3 Retry Commands (1m, 5m, 15m)
            Scheduler->>Adapter: queryStatus(ref="PAY-504")
            Adapter->>Biller: GET /payments/PAY-504
            Biller-->>Adapter: Still unreachable / pending
            Scheduler->>DB: Increment payments.retry_count (1 -> 2 -> 3)
        end

        Note over Scheduler,DB: Nightly Reconciliation Ingests Biller Settlement File (FR-26)
        Biller->>Scheduler: Upload Nightly Settlement CSV
        Scheduler->>DB: Compare CSV against Unknown payment "PAY-504"
        Note over Scheduler,DB: Reference "PAY-504" NOT present in settlement file -> Confirmed NOT Paid
        Scheduler->>DB: Transition Unknown -> Failed (reason="NOT_IN_SETTLEMENT_FILE")
        Scheduler->>Wallet: releaseHold(holdId, paymentId="PAY-504", reason="RECONCILIATION_NOT_PAID")
        Wallet->>DB: BEGIN TX -> UPDATE payment_holds SET status="RELEASED"
        Wallet->>DB: INSERT ledger_entries (HELD -352.50 & AVAILABLE +352.50)
        Wallet->>DB: Transition Failed -> Refunded & INSERT transition + audit_log
        Wallet->>DB: COMMIT TX
        Scheduler->>EventBus: publish(PaymentFailedAndRefundedEvent(ref="PAY-504"))
        EventBus-->>Notif: Send SMS & Push Refund Confirmation
    end
```

---

## Diagram 6: Payment Lifecycle State Diagram (Section 2.5)
*Source file: `diagrams/state_diagram_payment_lifecycle.mmd`*

```mermaid
stateDiagram-v2
    direction TB

    [*] --> Initiated : Customer or Agent submits payment request (Idempotency-Key validated)

    state Initiated {
        [*] --> RunningFraudAndBalanceChecks
        RunningFraudAndBalanceChecks : Server-side Fee Calculation + Fraud Chain + Available Balance Check
    }

    Initiated --> FundsHeld : Fraud checks pass AND wallet has enough funds (Place Hold in Ledger)
    Initiated --> Rejected : Fraud check fails (blocked / limits / velocity) OR insufficient funds

    state FundsHeld {
        [*] --> FundsReservedInLedger
        FundsReservedInLedger : Total (Bill + Fee) moved from AVAILABLE to HELD ledger bucket
    }

    FundsHeld --> SentToBiller : Request dispatched to Biller Adapter with unique reference

    state SentToBiller {
        [*] --> AwaitingBillerResponse
        AwaitingBillerResponse : Live biller timeout = 10s (ElectroCo / AquaCo / TopUpNet)
    }

    SentToBiller --> Completed : Biller confirms payment (Capture Hold + Credit Fee & Agent Commission)
    SentToBiller --> Failed : Biller explicitly refuses payment (e.g. AquaCo error code)
    SentToBiller --> Unknown : No answer within 10s timeout OR async pending without callback

    state Unknown {
        [*] --> HoldingFundsPendingVerification
        HoldingFundsPendingVerification : STRICT RULE — Never auto-refund while Unknown! Re-query at 1m, 5m, 15m then wait for Nightly Reconciliation
    }

    Unknown --> Completed : Biller later confirms via Async Callback, Retry Query, or Settlement File (Capture Hold)
    Unknown --> Failed : Biller later refuses OR Nightly Reconciliation confirms no payment received

    state Failed {
        [*] --> PendingHoldRelease
        PendingHoldRelease : Biller confirmed non-payment, prepare atomic hold reversal
    }

    Failed --> Refunded : Hold released back to wallet AVAILABLE ledger bucket (SMS & Push sent)

    state Completed {
        [*] --> SettledFinal
        SettledFinal : FINAL STATE — Immutable (Post-completion dispute uses separate RefundRequest workflow)
    }

    state Rejected {
        [*] --> DeniedFinal
        DeniedFinal : FINAL STATE — Zero funds held or moved
    }

    state Refunded {
        [*] --> ReleasedFinal
        ReleasedFinal : FINAL STATE — Held money returned to customer available balance
    }

    Completed --> [*]
    Rejected --> [*]
    Refunded --> [*]
```

---

## Diagram 7: Database Entity-Relationship Diagram (17 Normalized Tables)
*Source file: `diagrams/er_diagram.mmd`*

```mermaid
erDiagram
    users ||--o| agents : "extends as terminal agent"
    users ||--|| wallets : "owns EGP wallet"
    wallets ||--o{ ledger_entries : "derives balance from"
    wallets ||--o{ payment_holds : "reserves funds in"
    billers ||--o{ biller_services : "offers"
    biller_services ||--o{ fee_rules : "priced by"
    biller_services ||--o{ payments : "targets"
    users ||--o{ payments : "initiates"
    agents |o--o{ payments : "assists for commission"
    payments ||--o| payment_holds : "backed by"
    payments ||--o{ payment_state_transitions : "logs lifecycle"
    payments ||--o{ notifications : "dispatches"
    payments ||--o{ refund_requests : "may request dispute refund"
    billers ||--o{ settlement_batches : "uploads nightly CSV"
    settlement_batches ||--o{ reconciliation_discrepancies : "flags mismatches"
    payments |o--o{ reconciliation_discrepancies : "referenced by"
    users ||--o{ idempotency_keys : "scopes requests"
    users |o--o{ audit_logs : "performed by actor"

    users {
        uuid id PK
        varchar national_id UK "14-digit Egyptian National ID"
        varchar full_name
        varchar email UK "Nullable unique login email (migration 0002)"
        varchar phone_number UK "E.164 +20 format"
        varchar password_hash "Argon2id hash"
        varchar role "CUSTOMER, AGENT, SUPPORT, ADMIN"
        varchar status "ACTIVE, BLOCKED"
        varchar verification_level "BASIC, VERIFIED"
        varchar locale "en-US or ar-EG notification language"
        timestamptz blocked_until "Set for 10m on velocity violation"
        timestamptz created_at
        timestamptz updated_at
    }

    agents {
        uuid user_id PK,FK
        varchar terminal_id UK
        varchar shop_name
        boolean is_active
        timestamptz registered_at
    }

    wallets {
        uuid id PK
        uuid user_id FK,UK
        varchar currency "EGP"
        integer lock_version "Optimistic/pessimistic concurrency guard"
        timestamptz created_at
        timestamptz updated_at
    }

    ledger_entries {
        uuid id PK
        uuid wallet_id FK
        varchar ledger_bucket "AVAILABLE, HELD, REVENUE"
        varchar entry_type "TOPUP, HOLD_DEBIT, HOLD_CREDIT, CAPTURE_HOLD, RELEASE_HOLD, FEE_INCOME, COMMISSION, DISPUTE_REFUND"
        decimal amount "NUMERIC(14,2) signed exact decimal"
        varchar reference_id "Payment or TopUp reference"
        varchar correlation_id "End-to-end trace ID"
        timestamptz created_at
    }

    payment_holds {
        uuid id PK
        uuid wallet_id FK
        uuid payment_id FK,UK
        decimal amount "NUMERIC(14,2) exact EGP"
        varchar status "ACTIVE, CAPTURED, RELEASED"
        timestamptz created_at
        timestamptz resolved_at
    }

    billers {
        uuid id PK
        varchar code UK "ELECTROCO, AQUACO, TOPUPNET, NETCO"
        varchar name
        varchar category "ELECTRICITY, WATER, MOBILE, INTERNET"
        varchar protocol_type "REST_JSON, SOAP_XML, ASYNC_WEBHOOK, BATCH_CSV"
        varchar active_api_version "v1, v2"
        varchar endpoint_url
        boolean is_active
        timestamptz created_at
    }

    biller_services {
        uuid id PK
        uuid biller_id FK
        varchar service_code UK
        varchar display_name
        decimal min_amount "NUMERIC(14,2) default 5.00"
        decimal max_amount "NUMERIC(14,2) default 10000.00"
        jsonb required_input_fields "e.g. meter_number regex"
        boolean is_active
    }

    fee_rules {
        uuid id PK
        uuid biller_service_id FK
        varchar strategy_type "FIXED, PERCENTAGE_MIN, TIERED, PROMO_ZERO"
        jsonb strategy_params "Exact decimal strings"
        timestamptz valid_from
        timestamptz valid_until
        boolean is_active
    }

    payments {
        uuid id PK
        varchar reference_number UK "PAY-YYYYMMDD-XXXX"
        varchar idempotency_key UK
        uuid customer_id FK
        uuid agent_id FK "Nullable for direct mobile app payments"
        uuid biller_service_id FK
        jsonb customer_biller_inputs "meter_number or phone_number"
        decimal bill_amount "NUMERIC(14,2)"
        decimal service_fee "NUMERIC(14,2)"
        decimal total_amount "NUMERIC(14,2)"
        decimal agent_commission "NUMERIC(14,2)"
        varchar status "Initiated, FundsHeld, Rejected, SentToBiller, Completed, Failed, Unknown, Refunded"
        varchar biller_reference "External biller receipt ID"
        varchar failure_reason
        integer retry_count "0 to 3 for Unknown state"
        varchar correlation_id
        timestamptz created_at
        timestamptz updated_at
    }

    payment_state_transitions {
        uuid id PK
        uuid payment_id FK
        varchar from_state
        varchar to_state
        varchar trigger_event
        varchar actor_type "CUSTOMER, SYSTEM, BILLER_CALLBACK, RECONCILIATION"
        integer latency_ms
        varchar error_code
        varchar correlation_id
        timestamptz transitioned_at
    }

    idempotency_keys {
        uuid id PK
        uuid user_id FK
        varchar idempotency_key UK
        varchar endpoint_path
        varchar request_sha256
        varchar processing_status "IN_PROGRESS, COMPLETED"
        integer http_status_code
        jsonb response_payload
        timestamptz created_at
        timestamptz expires_at
    }

    notifications {
        uuid id PK
        uuid payment_id FK
        uuid user_id FK
        varchar channel "SMS, PUSH, EMAIL"
        varchar recipient_address
        varchar template_code
        text rendered_message
        varchar delivery_status "PENDING, SENT, RETRYING, UNDELIVERED"
        integer attempt_count "Max 4 (1 initial + 3 retries)"
        varchar last_error
        timestamptz last_attempted_at
        timestamptz created_at
    }

    refund_requests {
        uuid id PK
        uuid payment_id FK
        uuid requested_by_user_id FK
        uuid reviewed_by_support_id FK
        varchar status "PENDING, APPROVED, REJECTED"
        text reason
        timestamptz created_at
        timestamptz reviewed_at
    }

    settlement_batches {
        uuid id PK
        uuid biller_id FK
        date settlement_date
        varchar file_name
        varchar file_sha256 UK
        integer total_rows
        decimal total_settled_amount "NUMERIC(14,2)"
        integer matched_count
        integer discrepancy_count
        varchar status "PROCESSED, FAILED"
        timestamptz processed_at
    }

    reconciliation_discrepancies {
        uuid id PK
        uuid batch_id FK
        uuid payment_id FK "Nullable if missing internally"
        varchar biller_reference
        varchar discrepancy_type "PAID_AT_BILLER_FAILED_INTERNAL, MISSING_AT_BILLER, AMOUNT_MISMATCH, LATE_CALLBACK_ON_FINAL"
        decimal internal_amount "NUMERIC(14,2)"
        decimal biller_amount "NUMERIC(14,2)"
        varchar resolution_status "OPEN, UNDER_REVIEW, RESOLVED"
        text support_notes
        timestamptz created_at
    }

    audit_logs {
        uuid id PK
        uuid actor_id FK
        varchar actor_role
        varchar action_type "TOPUP, HOLD, CAPTURE, RELEASE, COMMISSION, BLOCK_ACCOUNT, CONFIG_UPDATE, BILLER_EDIT"
        varchar entity_type
        uuid entity_id
        text reason
        jsonb before_state
        jsonb after_state
        varchar correlation_id
        timestamptz created_at
    }

    system_configurations {
        varchar config_key PK "e.g. basic_daily_limit_egp, velocity_max_count"
        varchar config_value "Stored as exact string/decimal"
        varchar value_type "DECIMAL, INTEGER, STRING, DATETIME"
        text description
        uuid updated_by_admin_id FK
        timestamptz updated_at
    }
```

---

## Diagram 8: Deployment, Docker Compose & GitHub Actions CI/CD Pipeline
*Source file: `diagrams/deployment_cicd_pipeline.mmd`*

```mermaid
flowchart TB
    subgraph DevWorkflow["Developer Workflow & Branch Governance (Protected main)"]
        Dev["Developer Feature Branch (feat/*, docs/*, fix/*)"]
        PR["Pull Request + Mandatory Peer Review + AI Commit Disclosure"]
        Main["Protected main Branch & Git Tag (phase-1 / final)"]
    end

    subgraph GitHubActions["GitHub Actions Automated CI/CD Pipeline (.github/workflows/ci.yml)"]
        JobLint["Job 1: Lint & Security Gate (Ruff check, Ruff format, Bandit S rules, Zero Float Check)"]
        JobTest["Job 2: Unit, Integration & Hard-Case Tests (Pytest + Live Postgres 16 Container, Coverage >= 70%)"]
        JobBuild["Job 3: Container Build Verification (docker build app & mock-billers)"]
        JobDeploy["Job 4 (Phase 2 main): Local Deploy + /health Probe + Rollback Guard"]
    end

    subgraph DockerStack["Docker Compose Local Runtime (paylink-network)"]
        AppC["PayLink API Container (Python 3.12-slim / FastAPI / Non-Root)\nPort 8000: /health, /docs, /catalog, /api/v1/*"]
        DBC[("PostgreSQL 16 Alpine Container\nPort 5432: 17 Tables, NUMERIC(14,2)\nVolume: pgdata | Health: pg_isready")]
        MockC["Mock Billers Container\nPort 8001: ElectroCo v1/v2, AquaCo SOAP, TopUpNet Async"]
        BrokerC["Phase 2 Evolution: Message Broker / Event Bus\n(Decoupled Notifications & Nightly Reconciliation Workers)"]
    end

    Dev --> PR
    PR --> JobLint
    JobLint --> JobTest
    JobTest --> JobBuild
    JobBuild -->|All Green + Peer Approval| Main
    Main --> JobDeploy
    JobDeploy --> AppC
    JobDeploy --> DBC
    JobDeploy --> MockC

    AppC -- "SQLAlchemy 2.0 ACID + SELECT FOR UPDATE" --> DBC
    AppC -- "10s Timeout + HMAC-SHA256 + X-Correlation-ID" --> MockC
    MockC -- "Async Callback: POST /api/v1/callbacks/topupnet" --> AppC
    AppC -. "Phase 2 Event-Driven Split" .-> BrokerC
```
