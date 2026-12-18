# AI-BOS feature status

Status reflects code inspected in this workspace. “Complete” means implemented within the documented scope, not production certification.

| Area | Status | Notes |
|---|---|---|
| Existing Flask application and legacy medicine compatibility | PARTIALLY COMPLETE | Existing app retained; `Medicine` remains an alias over `medicines`. |
| Local sign-in secret setup | COMPLETE | Development startup creates/reuses a random local key when launched directly, through Flask, or through VS Code; production requires the configured environment secret. |
| Pharmacy account registration | PARTIALLY COMPLETE | Signup assigns Admin, Pharmacist, Warehouse Manager, or Finance Manager and one of the configured MedixCare branches; supplier accounts and invitations are not implemented. |
| Low-stock alerts | PARTIALLY COMPLETE | Dashboard alerts and in-app toasts use sellable batch stock, initialized inventory fallback, and configured thresholds; SMS sends through an optional provider webhook after setup. |
| Tenant context and current product/inventory/outlet reads | PARTIALLY COMPLETE | Business identity reload and common scopes exist; not all records have direct ownership or outlet authorization is inconsistent in some legacy endpoints. |
| Industry registry/configuration | PARTIALLY COMPLETE | Pharmacy signup is the only exposed onboarding path; internal starter category metadata remains from the earlier architecture work. |
| Pharmacy product catalog attributes | PARTIALLY COMPLETE | Additive fields and API serialization/validation implemented; no variants, unit conversion engine, or search-by-barcode endpoint yet. |
| Pharmacy catalog schema migration | PARTIALLY COMPLETE | Additive migration applied by the Flask reloader; verified catalog columns and current table counts in a clean online backup. |
| Batch and expiry | PARTIALLY COMPLETE | Batch intake, list, FEFO-like sale ordering, and expiry query exist; batch cost/status/write-off and allocation ledger absent. |
| Inventory and stock movement ledger | PARTIALLY COMPLETE | Shared inventory endpoints record movements; legacy batch and sale flows bypass this service. |
| Sales / invoice | PARTIALLY COMPLETE | Multi-item cart checkout and invoice items are implemented with atomic stock allocation; payments, returns, prescription workflow, and historical COGS remain incomplete. |
| Suppliers and purchasing | NOT IMPLEMENTED | No purchase-order or goods-receipt service. |
| Customers | PARTIALLY COMPLETE | Basic business-owned profile and sale association; no segments or privacy communication workflow. |
| Expenses / cash / financial operations | NOT IMPLEMENTED | No expense, register, reconciliation, or payment ledger. |
| Reports | PARTIALLY COMPLETE | Basic existing sales summaries; exports and audited historical profit unavailable. |
| AI chat | PARTIALLY COMPLETE | Some deterministic tenant-scoped intents; generic LLM fallback, no provider abstraction, history, memory, actions, or multilingual assurance. |
| Forecasting and replenishment | PARTIALLY COMPLETE | A labeled 7-day estimate weights recent sales against a 28-day baseline; there is no forecast backtesting, lead-time, or safety-stock model. |
| Notifications | PARTIALLY COMPLETE | In-app alert banner/toast plus an optional SMS webhook; SMS is off until a provider endpoint and token are configured. |
| AI Action Centre | NOT IMPLEMENTED | No proposal/approval/execution lifecycle. |
| Responsive UI redesign | NOT IMPLEMENTED | Existing frontend retained; full design and workflow audit is still needed. |
| API docs / README / architecture docs | COMPLETE | Updated to reflect actual implementation and limitations. |
| Automated tests | PARTIALLY COMPLETE | Full current suite passed before this latest branch/role change; rerun is pending. End-to-end pharmacy acceptance and desktop/mobile UI checks remain unimplemented. |
| Acceptance test / desktop and mobile review | NOT IMPLEMENTED | Requires a runnable app, isolated DB, and browser validation. |
| Production backup/restore | PARTIALLY COMPLETE | Current SQLite backup passes integrity check; no pre-migration backup existed and restore has not been exercised. |

## Changed files in this implementation

- `.gitignore`, `backend/shared/utils/auth_middleware.py`, `backend/app.py`, `backend/services/auth_service/routes/auth.py`, `frontend/index.html`, `frontend/js/app.js` — local development key setup and pharmacy role/branch registration.
- `backend/industries/` — industry interface, registry, pharmacy module, and starter category metadata.
- `backend/core/models/product.py`, `backend/core/migrations/pharmacy_catalog.py`, `backend/core/migrations/medical_store_defaults.py` — pharmacy product fields and initial MedixCare branches.
- `backend/services/inventory_service/routes/product_route.py`, `backend/core/routes/business_route.py`, `backend/app.py` — catalog API, industry validation, industry endpoints, and migration registration.
- `backend/services/ai_service/modules/demand_prediction.py`, `replenishment.py`, `routes/ai_route.py` — transparent low-data handling, outlet-filtered forecasting, and configured reorder targets.
- `tests/test_local_auth_config.py`, `tests/test_industries.py`, `tests/test_migrations.py`, `tests/test_api_inventory.py` — local secret, registration, registry, pharmacy catalog, migration, and forecast expectation coverage. Python tests could not run here.
- `README.md`, `backend/API_DOCS.md`, `docs/source_architecture.md`, `docs/industry_modules.md` — user/developer documentation.
- `instance/jwt_secret.key` — generated local development signing key; Git-ignored and persistent across restarts.

## Next implementation phases

1. Make business registration provision business and first outlet safely; migrate users with explicit owner assignment.
2. Unify batch and inventory balances behind one service; persist immutable batch allocations and sale movements.
3. Add purchase orders, supplier invoices/payments, and historical costs; batch stock receipt is available.
4. Add sale line items, payment/refund records, expenses, cash shifts, and historical financial reporting.
5. Finish scoped authorization audit for every endpoint and model.
6. Add provider-independent AI tools, usage/audit, memory controls, and human-approved actions.
7. Configure a production SMS provider, then add report exports/retention and complete pharmacy UI workflows.
8. Run migrations and acceptance tests on disposable and backed-up databases, then validate desktop/mobile UI.
