# AI-BOS source architecture audit

## Audit baseline

- Repository branch: `main`
- HEAD at audit: `c850f0b503f77e8cef4ce9fb66ec496574a54276`
- At audit start, `app.log` and `pharmacy.db` were already modified, with Python bytecode already untracked. The application was running with Flask's debug reloader; after source edits, it reloaded and the database file grew by 8 KB while the new additive migration was registered. The original user-modified database was therefore migrated in place during this task.
- Main entry: `backend/app.py`; SQLAlchemy base and engine: `backend/database.py`; SPA: `frontend/index.html`, `frontend/js/app.js`, `frontend/js/api.js`.
- The `py` launcher reports no registered Python runtime and no `sqlite3` CLI is available to the regular shell. Python 3.12 was reached through an approved isolated virtual environment for testing and read-only database inspection.

## Source map inspected

- Models: `BusinessProfile`, `Product`/legacy `Medicine`, `User`, `Outlet`, `Batch`, `Inventory`, `StockMovement`, `Sale`, `Invoice`, `Customer`, `AuditLog`.
- Migrations: generic product fields, business ownership backfill, and business-scoped SKU uniqueness.
- Route groups: auth, business profile, outlet, product/medicine, batch, inventory, sales, customers, reports, and AI.
- Middleware and services: JWT validation, database-loaded business identity, role checks, outlet access helper, audit logging, tenant query helpers, chat engine, demand prediction, anomaly detection, and replenishment.
- Frontend: one-page navigation, API wrapper, demo data, sales/POS, stock and batch views, reports, and AI hub.
- Tests: isolated SQLite fixture, migration preservation tests, inventory model and API/business-isolation tests.

## Current architecture and observed behavior

1. Product catalog storage uses the legacy `medicines` table. This preserves IDs and foreign-key expectations but makes product naming an implementation detail shared by old and new APIs.
2. Business ownership is present on profiles, users, outlets, products, and customers. Batches and sales derive tenancy by joining parent product and outlet. Inventory and movements have explicit business IDs.
3. `load_business_context` reloads the user from the database, preventing a forged token role/business claim from changing tenant identity. Outlet authorization checks business and assigned outlet.
4. Self-service registration now creates an admin owner, business profile, and first outlet atomically. Staff invitation and role assignment workflows remain incomplete.
5. Batch receipt writes only the `batches` table. Separate inventory initialization/adjustment writes `inventory` and `stock_movements`; the ledgers are not yet reconciled.
6. Sales allocate unexpired batches in expiry-date order, then persist one sale and invoice in a transaction. They do not persist batch allocations, write stock movements, or capture historical cost at sale time. Sale and invoice rows do not have explicit business ownership.
7. Sales are one product per request, quantities and costs are integer/float legacy fields, and profit reports use the product's current cost. They are not a historical COGS ledger.
8. Chat intent responses use deterministic scoped queries for supported metrics. Unknown questions may use an LLM fallback with general guidance; conversation history, provider management, memory, controlled action tools, and AI audit tracking are absent.
9. Demand prediction previously returned fixed values on sparse data. It now reports insufficient history or a transparent 30-day rate estimate. Replenishment now requires a configured reorder level or available estimate rather than inventing a default quantity.
10. The frontend includes demo data and several legacy pharmacy-specific labels. The source review did not establish that every button or display is connected to live APIs.

## Safety and migration notes

- Startup currently applies additive migrations directly to the configured database. Always back up a target database and validate migrations against a separate copy before rollout.
- The running app applied the new catalog migration to `pharmacy.db` during its automatic reload. No pre-migration copy was available. A SQLite online backup was created at `instance/backups/pharmacy-after-reload-20261218-033054.db` and passed `PRAGMA integrity_check`. The backup contains 1 business, 3 users, 2 outlets, and 9 products; it contains no sales, invoices, customers, batches, inventory rows, or stock movements. The new pharmacy catalog columns are present.
- The isolated automated test suite passed: 22 tests passed in 9.09 seconds. Frontend JavaScript syntax checks also passed with Node.
- The new pharmacy catalog migration adds optional columns and a business-scoped barcode index. It fails without changing the transaction if duplicate in-business barcodes exist.
- Local development startup creates and reuses a persistent random JWT key in ignored `instance/jwt_secret.key` when no environment key is set. `AI_BOS_ENV=production` disables local key generation and keeps startup fail-closed.
- The migration is additive and does not drop columns or rewrite historical records. A verified current-state backup exists in the ignored `instance/backups` directory; no restore test has been performed. Do not attempt hand-written SQLite column drops on a live database.
- No commits or destructive Git commands were performed.
