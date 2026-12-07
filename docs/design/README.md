# PayLink Design Pack — Phase 1 (8 Mermaid `.mmd` Diagrams)

This folder contains the complete, cross-verified architectural design models for **PayLink**, standardized exclusively in **Mermaid (`.mmd`)** source format and adhering strictly to Sections 2, 3, and 4 of the *PayLink Year Work Project — Student Brief*.

All **8 diagrams** enforce **Clean Architecture (4-layer Hexagonal Modular Monolith)**, **SOLID Principles**, **Clean Code**, **End-to-End Security & Transaction Monitoring**, **SEO / Semantic OpenAPI 3.1 Principles**, and **7 GoF Design Patterns**—with **zero backend implementation code**.

---

## 1. Diagram Inventory (8 Mermaid Source Files)

| # | Diagram Name | Mermaid File | Description & Brief Coverage |
| :--- | :--- | :--- | :--- |
| **1** | **Clean Architecture, Security, Monitoring & SEO Blueprint** | `architecture_clean_monitoring.mmd` | 4-layer Hexagonal Modular Monolith across all 8 modules, TLS 1.3 + JWT/RBAC edge guard, `X-Correlation-ID` tracing, SHA-256 `Idempotency-Key` guard, and SEO/Semantic OpenAPI 3.1 + JSON-LD public catalog layer (`X-Robots-Tag: noindex` on private routes). |
| **2** | **Use-Case Diagram** | `use_case_diagram.mmd` | Maps 5 primary actors + 6 external systems/schedulers to **24 use cases** organized across all **8 required modules**, tracing **FR-1 through FR-40**. |
| **3** | **Domain & Design Patterns Class Diagram** | `class_diagram.mmd` | Clean Architecture domain model applying **7 GoF Design Patterns** (State, Adapter, Factory, Strategy, Decorator, Chain of Responsibility, Observer + Command) with strict SRP, OCP, LSP, ISP, and DIP enforcement. |
| **4** | **Sequence Diagram: Pay a Bill** | `sequence_pay_bill.mmd` | End-to-end execution of Section 2.2 (Steps 1–8): bill inquiry, server-side fee calculation, idempotency replay guard (Hard Case #1), fraud chain, pessimistic `SELECT ... FOR UPDATE` hold in immutable ledger (Hard Case #4), 10s biller call, hold capture + fee revenue + 40% agent commission, and async SMS & Push observers (Hard Case #5). |
| **5** | **Sequence Diagram: Refund a Failed Payment** | `sequence_refund_failed_payment.mmd` | Both refund paths: **Path A** (immediate AquaCo SOAP refusal -> `Failed` -> paired immutable `RELEASE_HOLD` ledger entries -> `Refunded` -> SMS & Push, Hard Case #3) and **Path B** (ElectroCo 12s timeout -> `Unknown` with funds held -> 3 retries at 1m/5m/15m -> nightly reconciliation confirms non-payment -> `Failed` -> `Refunded`, Hard Case #2). |
| **6** | **Payment Lifecycle State Diagram** | `state_diagram_payment_lifecycle.mmd` | Exact Section 2.5 Finite State Machine (`Initiated`, `FundsHeld`, `Rejected`, `SentToBiller`, `Completed`, `Failed`, `Unknown`, `Refunded`) marking final states and prohibiting automatic refunds while `Unknown`. |
| **7** | **Database ER Diagram (17 Tables)** | `er_diagram.mmd` | Normalized PostgreSQL 16 schema comprising **17 tables** (exceeding the 10-table minimum) using `NUMERIC(14,2)` exact decimals, append-only `ledger_entries`, `payment_state_transitions`, `idempotency_keys`, `audit_logs`, `refund_requests`, `system_configurations`, and reconciliation tables. |
| **8** | **Deployment, Docker Compose & CI/CD Pipeline Diagram** | `deployment_cicd_pipeline.mmd` | End-to-end GitHub branch protection workflow, 3-job GitHub Actions CI (`lint`, `test >= 70%`, `docker-build`), Docker Compose runtime topology (`app`, `db`, `mock-billers`), `/health` rollback guard, and Phase 2 Event Broker evolution hook. |

> **Instant Preview:** Open `all_diagrams_preview.md` in VS Code or GitHub to inspect all **8 rendered Mermaid diagrams** in a single document, or paste any `.mmd` file into [Mermaid Live Editor](https://mermaid.live).

---

## 2. Seven Design Patterns Alignment (Clean Architecture & SOLID)

1. **State Pattern (`IPaymentState` + 8 Concrete State Classes):** Enforces the exact Section 2.5 lifecycle and prevents illegal transitions (such as `Unknown -> Refunded` or `Completed -> Failed`).
2. **Adapter Pattern (`IBillerPaymentPort`, `IBillerInquiryPort`, `ElectroCoAdapter`, `AquaCoSoapAdapter`, `TopUpNetAsyncAdapter`, `NetCoBatchCsvAdapter`):** Isolates REST/JSON (v1 & signed piaster v2), SOAP/XML, Async Webhook, and Batch CSV protocols. Segregates `IBillerInquiryPort` (ISP) so batch-only `NetCo` is never forced to implement live inquiry.
3. **Factory Pattern (`BillerAdapterFactory`):** Resolves the concrete adapter and active API version (`v1` vs `v2`) dynamically from configuration without modifying `PayBillUseCase` (OCP / DIP).
4. **Strategy Pattern (`IFeeStrategy`, `FixedFeeStrategy`, `PercentageWithMinFeeStrategy`, `TieredFeeStrategy`):** Encapsulates interchangeable exact-decimal fee rules for Electricity/Water, Mobile Top-Up, and Internet.
5. **Decorator Pattern (`PromotionalZeroFeeDecorator`):** Wraps any `IFeeStrategy` to waive fees to `0.00 EGP` during configurable promotional start/end dates without duplicating strategy classes.
6. **Chain of Responsibility (`FraudCheckHandler` -> `BlockedAccountRule` -> `SingleLimitRule` -> `DailyLimitRule` -> `VelocityWindowRule`):** Evaluates independent risk controls sequentially and short-circuits on the first breach.
7. **Observer + Command Patterns (`IDomainEventBus`, `SMSNotificationObserver`, `PushNotificationObserver`, `AuditTrailObserver`, `RequeryUnknownPaymentCommand`, `RetryNotificationCommand`):** Decouples notifications/auditing from core settlement (Hard Case #5) and encapsulates retryable commands (1m/5m/15m biller requeries; 3 notification retries).

---

## 3. Documented AI Design Errors Caught and Corrected (Rubric Evidence)

| # | Flawed AI Draft Output | Why It Was Wrong / Risky | Correction Applied in Final Mermaid Diagrams |
| :--- | :--- | :--- | :--- |
| **1** | Client-supplied fee (`fee=2.50`) in `sequence_pay_bill.mmd` | Price-tampering vulnerability—a malicious client could submit `fee=0.00`. | `PayBillUseCase` always recomputes the authoritative fee server-side via `IFeeStrategy` + `PromotionalZeroFeeDecorator`. |
| **2** | Updating cached balance directly on hold release in `sequence_refund_failed_payment.mmd` | Violates FR-5 (*"Every balance change creates a ledger entry; balances are computed from the ledger"*). | Both hold placement and hold release insert paired immutable `ledger_entries` rows (`HELD` and `AVAILABLE` buckets) inside a `SELECT ... FOR UPDATE` ACID transaction. |
| **3** | Missing State Pattern, Factory, Decorator, `SingleLimitRule`, and SRP/ISP violations in `class_diagram.mmd` | Domain entity `Payment` called adapters/fraud directly, batch-only `NetCo` had live inquiry, and Section 2.5 State Pattern was omitted. | Introduced `PayBillUseCase` coordinator, segregated `IBillerInquiryPort` vs `IBillerPaymentPort`, and added all 8 `IPaymentState` classes, `BillerAdapterFactory`, `PromotionalZeroFeeDecorator`, `SingleLimitRule`, and `IRetryCommand`. |
| **4** | Missing Timeout -> `Unknown` -> Reconciliation refund path in `sequence_refund_failed_payment.mmd` | Only covered immediate AquaCo refusal and skipped Hard Case #2 timeout handling. | Added Path A (AquaCo SOAP refusal) and Path B (ElectroCo 12s timeout -> `Unknown` -> 3 retries -> nightly reconciliation -> `Failed` -> `Refunded`) with an explicit guard forbidding auto-refund on `Unknown`. |
| **5** | Missing `idempotency_keys`, `payment_state_transitions`, `system_configurations`, `refund_requests`, and `users.blocked_until` in `er_diagram.mmd` | Left FR-10, FR-19, FR-20, FR-24, and FR-27 without schema persistence. | Expanded `er_diagram.mmd` to **17 normalized tables** with `NUMERIC(14,2)` exact decimals and `correlation_id` tracing. |
| **6** | Omitting Push notifications, 40% agent commission, and contradicting final `Completed` state in FR-27 | Violated FR-22 (SMS **and** Push), FR-17 (agent commission), and Section 2.5 (`Completed` is final). | Added SMS + Push observers, `FEE_INCOME` + 40% `COMMISSION` ledger entries, and modeled FR-27 post-completion disputes via the separate `refund_requests` table posting a compensating `DISPUTE_REFUND` ledger entry while keeping `Payment.status = Completed` immutable. |
