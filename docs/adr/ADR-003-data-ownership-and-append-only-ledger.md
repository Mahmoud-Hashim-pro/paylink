# ADR-003: Module Data Ownership, Append-Only Ledger & Database Immutability

- **Status:** Accepted
- **Date:** 2026-12-07
- **Author:** Mohamed Tamer (Phase 2 Architecture & Design Lead) · Reviewed by Mahmoud Hashim & John Sameh

## Context
PayLink holds customers' EGP funds. Section 2.3 / FR-5 mandates that *"a balance is the sum of its ledger entries; you never overwrite a balance directly."* Hard Case #4 requires zero negative balances under simultaneous requests from the same wallet, and FR-25 requires 100% immutable audit trails.

## Options Considered

| Option | Pros | Cons / Risks |
| :--- | :--- | :--- |
| **Option A: Shared PostgreSQL 16 with Strict Module Table Ownership + Append-Only Ledger + DB Triggers (Chosen)** | Single ACID transaction spans wallet lock (`SELECT ... FOR UPDATE`), paired `ledger_entries` inserts, `payment_holds`, `payment_state_transitions`, and `audit_logs`; PostgreSQL `BEFORE UPDATE OR DELETE` triggers enforce hardware-level immutability (`ST-37`, `ST-38`); `NUMERIC(14,2)` eliminates floating-point drift. | Modules share one database server, requiring strict repository ownership discipline. |
| **Option B: Mutable `wallets.available_balance` Column** | Faster reads (`SELECT available_balance`). | Violates FR-5; silent balance overwrites lose forensic history; partial rollbacks cause untraceable financial drift. |
| **Option C: Database-per-Module (8 Separate Postgres Instances)** | Physical storage isolation. | Eliminates ACID transactions between `payment_holds`, `ledger_entries`, and `payments`; introduces eventual-consistency double-spend windows under Hard Case #4. |

## Decision
Use a single **PostgreSQL 16** cluster managed via **Alembic migrations** (`alembic/versions/0001_initial_17_tables_and_immutability.py` and `0002_add_user_email.py`) with strict logical ownership across all **17 normalized tables**:
- **`accounts_wallet` owns:** `users`, `agents`, `wallets`, `ledger_entries`, `payment_holds`, `audit_logs`
- **`biller_catalog` owns:** `billers`, `biller_services`
- **`fees_commissions` owns:** `fee_rules`, `system_configurations`
- **`payment_processing` owns:** `payments`, `payment_state_transitions`, `idempotency_keys`, `refund_requests`
- **`notifications` owns:** `notifications`
- **`reconciliation` owns:** `settlement_batches`, `reconciliation_discrepancies`

Database triggers (`trg_immutable_ledger_entries`, `trg_immutable_audit_logs`) block any `UPDATE` or `DELETE` at the engine level. Concurrent debits serialize via `SELECT ... FOR UPDATE` on `wallets` (plus per-wallet mutex for SQLite dev tests).

## Consequences
- **Positive:** 0.00 EGP ledger drift verified across all **289 automated tests** (`AT-47`, `IT-10` 100-thread race, `PT-50`), and database-enforced audit & ledger immutability (`ST-37`, `ST-38`).
- **Trade-off:** Balance reads execute indexed `SUM(amount)` queries on `(wallet_id, ledger_bucket, created_at)`. At multi-million-row scale, periodic ledger checkpoints/materialized views can be added transparently without changing the append-only invariant.
