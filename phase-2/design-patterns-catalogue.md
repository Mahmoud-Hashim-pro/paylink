# PayLink Design Patterns Catalogue & AI Refactoring Critique (Phase 2)

Per Section 4 (Phase 2, Deliverable #3) of the *PayLink Student Brief*, this catalogue documents **7 GoF Design Patterns** applied in the PayLink backend (exceeding the minimum of 5): the real engineering problem, naive code before refactoring, the AI refactoring prompt & response, our honest critique of what was wrong/risky in the AI draft, the final verified implementation, and exact repository locations.

---

## 1. Repository Pattern-to-Folder Mapping Table

| # | GoF Pattern | Category | Repository Location | Automated Test Coverage |
| :--- | :--- | :--- | :--- | :--- |
| **1** | **State Pattern** | Behavioral | `src/modules/payment_processing/domain/states.py` & `payment.py` | `UT-01..UT-14` (`94.44%`–`96.15%`) |
| **2** | **Adapter Pattern** | Structural | `src/modules/biller_integration/infrastructure/adapters.py`, `electroco_v2_adapter.py`, `ports/biller_ports.py` | `UT-45..UT-49`, `IT-07`, `IT-24`, `ST-21`, `ST-22` |
| **3** | **Factory Pattern** | Creational | `src/modules/biller_integration/application/factory.py` | `UT-45`, `IT-23` (GasCo), `IT-24` (ElectroCo v2) |
| **4** | **Strategy Pattern** | Behavioral | `src/modules/fees_commissions/domain/strategies.py` | `UT-15..UT-22`, `AT-42`, `PT-21..PT-24` |
| **5** | **Decorator Pattern** | Structural | `src/modules/fees_commissions/domain/strategies.py` (`FeeDecorator`, `FeeCapDecorator`, `PromotionalZeroFeeDecorator`) | `UT-23..UT-26`, `IT-30`, `IT-39`, `PT-42`, `test_pattern_enhancements.py` |
| **6** | **Chain of Responsibility** | Behavioral | `src/modules/fraud_checks/domain/rules.py` | `UT-30..UT-39` (`98.89%`), `IT-32..IT-37`, `ST-31..32` |
| **7** | **Observer & Command Patterns** | Behavioral | `src/core/patterns.py` (`ICommand`, `CommandInvoker`), `src/modules/notifications/domain/observer_command.py`, `application/observers.py`, `biller_integration/application/factory.py` (`RequeryUnknownPaymentCommand`) | `UT-50` (`94.74%`), `IT-04..IT-06`, `IT-11..IT-13`, `test_pattern_enhancements.py` |

---

## 2. Pattern-by-Pattern Refactoring Notes & Honest AI Critiques

### Pattern 1: State Pattern (Payment Lifecycle Finite State Machine — Section 2.5)
- **Problem:** Managing 8 payment states (`Initiated`, `FundsHeld`, `Rejected`, `SentToBiller`, `Completed`, `Failed`, `Unknown`, `Refunded`) with nested `if status == ...` checks risks illegal transitions such as auto-refunding an `Unknown` payment (double-spend) or mutating a final `Completed` payment.
- **Code Before:**
  ```python
  if payment.status == "Unknown":
      payment.status = "Refunded"  # Bug: allows silent illegal transition!
  ```
- **AI Refactoring Prompt & Answer:** Asked Gemini 4 to refactor payment status strings into a GoF State Pattern (`IPaymentState` + 8 concrete subclasses). The initial AI draft allowed `UnknownState.refund()` to release funds after 3 retries and allowed `CompletedState.refund()` for FR-27 customer disputes.
- **Critique of AI Answer (Rejected & Fixed):** Both transitions directly violate Section 2.5 (*"`Unknown` is never refunded automatically; `Completed`, `Rejected`, and `Refunded` are final"*). We strictly prohibited `refund()` on `UnknownState` and `CompletedState`, requiring `Unknown -> Failed -> Refunded` only after confirmed non-payment, and modeled FR-27 disputes separately in `refund_requests` with a compensating `DISPUTE_REFUND` ledger entry.
- **Final Code:** `src/modules/payment_processing/domain/states.py` (`IPaymentState` raises `InvalidPaymentStateTransitionError` by default; `UnknownState` permits ONLY `confirm` and `fail`; `CompletedState`, `RejectedState`, `RefundedState` override `is_final() -> True`).

### Pattern 2 & 3: Adapter + Factory Patterns (Multi-Protocol Billers & ElectroCo v2 Containment)
- **Problem:** PayLink integrates with REST/JSON (ElectroCo v1 & signed piaster v2), SOAP/XML (AquaCo), Async Webhook REST (TopUpNet), and Batch CSV (NetCo). Branching by protocol inside `PayBillUseCase` violates SRP and OCP.
- **Code Before:**
  ```python
  if biller == "AQUACO":
      xml = f"<Pay>{amount}</Pay>"  # SOAP parsing + HTTP mixed into core payment service!
  elif biller == "ELECTROCO": ...
  ```
- **AI Refactoring Prompt & Answer:** Requested ISP-segregated ports, protocol adapters, and a factory. Initial AI draft forced `NetCoBatchCsvAdapter` to implement `inquire_bill()` throwing `NotImplementedError`, parsed AquaCo SOAP XML using Python's unsafe `xml.etree.ElementTree`, and left CSV cells unescaped.
- **Critique of AI Answer (Fixed):** Violated ISP (forcing batch-only NetCo to depend on live inquiry), exposed an **XML XXE vulnerability**, and allowed **CSV formula injection** (`=CMD|...`). We segregated `IBillerInquiryPort` from `IBillerPaymentPort`, replaced stdlib XML with `defusedxml.ElementTree` (verified by `ST-21`), added `sanitize_csv_cell()` (`ST-22`), and added `BillerAdapterFactory.register_adapter()` + `ElectroCoV2Adapter` (`PR #5`: 0 lines changed in all other 7 modules).
- **Final Code:** `src/modules/biller_integration/ports/biller_ports.py` (`IBillerPaymentPort`, `IBillerInquiryPort`, `IBillerSettlementPort`, `IBillerWebhookPort`), `infrastructure/adapters.py`, `infrastructure/electroco_v2_adapter.py`, `application/factory.py`. Application services resolve all adapters strictly through these segregated ports via `BillerAdapterFactory` with zero direct `infrastructure` imports.

### Pattern 4 & 5: Strategy + Decorator Patterns (Exact-Decimal Dynamic Fees & Zero-Fee Promotions)
- **Problem:** Each utility category uses a distinct fee algorithm (Fixed 2.50 EGP, Mobile 1.5% min 1.00 EGP, Internet tiered 2/4 EGP), and marketing admins activate time-bounded 0.00 EGP promotions for one biller at runtime without redeploying.
- **Code Before:**
  ```python
  fee = max(1.0, amount * 0.015) if cat == "MOBILE" else (2.0 if amount < 200 else 4.0)  # Float bug + <200 boundary bug!
  ```
- **AI Refactoring Prompt & Answer:** Prompted for Strategy + Decorator fee classes. Initial AI draft used `float` multiplication (`amount * 0.015`) and coded `amount < 200` (charging 4 EGP on exactly 200.00 EGP).
- **Critique of AI Answer (Fixed):** Binary `float` violates Section 2.6 rounding precision, and `"2 EGP up to 200 EGP"` is inclusive (`<= Decimal("200.00")`). We enforced strict `Decimal` + `ROUND_HALF_UP` via `quantize_egp()`, fixed `amount <= self._threshold`, and introduced an abstract `FeeDecorator(IFeeStrategy)` base class with both `PromotionalZeroFeeDecorator` and a reusable `FeeCapDecorator` (stacking verified in `tests/unit/test_pattern_enhancements.py`). At runtime, `build_fee_strategy()` currently composes `PromotionalZeroFeeDecorator` dynamically from `system_configurations`, while `FeeCapDecorator` is ready to stack onto the chain whenever a fee-cap rule is activated.
- **Final Code:** `src/modules/fees_commissions/domain/strategies.py`.

### Pattern 6: Chain of Responsibility (Fraud & Transaction Limit Risk Pipeline)
- **Problem:** Every payment must pass independent risk checks (account block / 10m velocity freeze -> 5–10,000 EGP single limit -> 5k/30k daily limit -> >5 payments in 60s velocity cap) and short-circuit with an exact machine-readable error code.
- **Code Before:** A 90-line monolithic `check_fraud()` function mixing SQL queries, limit constants, and side-effect updates to `users.blocked_until`.
- **AI Refactoring Prompt & Answer:** Refactored into `FraudCheckHandler` subclasses (`BlockedAccountRule -> SingleLimitRule -> DailyLimitRule -> VelocityWindowRule`). Initial AI draft only counted `Completed` payments toward daily limit and only counted successful payments toward velocity.
- **Critique of AI Answer (Fixed):** Counting only `Completed` payments lets a Basic user bypass the 5,000 EGP daily cap using concurrent held/slow payments (`IT-32`), and excluding failed attempts lets bots brute-force unlimited attempts (`Ambiguity #2`). Updated `FraudEvaluationService` to include `FundsHeld`, `SentToBiller`, `Unknown`, and `Completed` in daily quota and every initiated attempt in the 60s velocity window.
- **Final Code:** `src/modules/fraud_checks/domain/rules.py` & `application/fraud_service.py`.

### Pattern 7: Observer + Command Patterns (Fault-Isolated Notifications & Retries)
- **Problem:** Customers must receive SMS and Push receipts on completion/failure, failed notifications must retry 3 times then mark `UNDELIVERED` without rolling back a completed payment (Hard Case #5), and `Unknown` payments must re-query up to 3 times (`+1m/+5m/+15m`).
- **Code Before:** Calling `httpx.post(sms_url)` directly inside the payment DB transaction—a 503 SMS outage rolled back the customer's payment!
- **AI Refactoring Prompt & Answer:** Introduced `IDomainEventBus` (`InMemoryEventBus` + `RedisStreamEventBus`), `SMSNotificationObserver`, `PushNotificationObserver`, `RetryNotificationCommand`, and `RequeryUnknownPaymentCommand`. Initial AI draft published events *inside* the DB transaction and caught exceptions globally across all observers (so SMS failing skipped Push!).
- **Critique of AI Answer (Fixed):** Moved `event_bus.publish()` strictly **after** `db.commit()` and isolated each observer's `try/except` independently (`IT-11`, `IT-12`, `IT-13` prove SMS 503 retries 3 times -> `UNDELIVERED` while payment stays `Completed` and Push still succeeds!).
- **Final Code:** `src/core/patterns.py` (`ICommand`, `CommandInvoker`), `src/modules/notifications/domain/observer_command.py`, `application/observers.py`, `src/infrastructure/event_bus.py`, `src/infrastructure/worker.py`. Both `RetryNotificationCommand` and `RequeryUnknownPaymentCommand` implement `ICommand.execute()` (with `execute_once()` kept for backward compatibility); `CommandInvoker` provides a uniform dispatcher verified in `tests/unit/test_pattern_enhancements.py` (while existing services invoke `execute()` / `execute_once()` directly today).
