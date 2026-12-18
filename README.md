# AI-BOS — AI Business Operating System

**Your Business. Your Intelligence. Your Control.**

AI-BOS is an extensible, Flask-based business operating platform designed to support multiple types of shops and businesses. It combines business-scoped authentication, product and outlet management, inventory, sales, reports, supply orders, notifications, and AI-assisted decision support in one application.

The current release is a pharmacy-first implementation. It uses a shared business and inventory core, keeps compatibility with the legacy `medicines` table and `Medicine` model alias, and exposes industry metadata as the foundation for future multi-business expansion.

**Developer:** Het Bhatt

## Table of contents

- [Project overview](#project-overview)
- [Core features](#core-features)
- [How AI-BOS works](#how-ai-bos-works)
- [Application workflows](#application-workflows)
- [Project structure](#project-structure)
- [Technology stack](#technology-stack)
- [Configuration](#configuration)
- [Run locally](#run-locally)
- [Main API areas](#main-api-areas)
- [Testing](#testing)
- [Current limitations](#current-limitations)
- [Future implementation: multi-business expansion](#future-implementation-multi-business-expansion)
- [Documentation](#documentation)

## Project overview

AI-BOS is designed to help different types of businesses manage daily operations from a single web portal:

- Users sign in with a JWT and receive access based on their role and assigned outlet.
- Each business operates in a tenant boundary, so products, outlets, inventory, sales, customers, and reports are scoped to the authenticated business.
- The frontend communicates with Flask REST APIs.
- SQLAlchemy stores data in SQLite by default or PostgreSQL when `DATABASE_URL` is configured.
- Industry-specific rules and workflows can be applied over shared models and services.
- AI features use deterministic tenant-scoped database queries where possible and fall back to a local Ollama model for unsupported general questions.

The repository is an incremental implementation. The current version contains working pharmacy workflows, while the long-term goal is to support grocery shops, electrical shops, clothing stores, and other business types through reusable shared services and industry-specific modules.

## Core features

### Authentication and access control

- JWT-based sign-in and protected API routes.
- Pharmacy account registration for Admin, Pharmacist, and Warehouse Manager roles.
- Branch selection from configured MedixCare outlets.
- Database-loaded business identity to prevent forged token business claims.
- Role checks and outlet authorization for protected workflows.
- Development-only persistent JWT key generation; production requires a configured secret.

### Business and industry configuration

- Business profile read/update APIs.
- Registered industry metadata at `/industries/`.
- Pharmacy is the only exposed registration workflow in the current release.
- Shared configuration is the foundation for future industry modules without duplicating authentication or stock ledgers.
- The future platform will select an industry during setup and load that industry's catalog fields, units, navigation, validation, reports, and workflows.
- Pharmacy catalog fields include brand name, generic name, active ingredient, strength, dosage form, prescription classification, barcode, manufacturer, package sizes, MRP, and reorder values.

### Product and outlet management

- Add and list business-owned products.
- Legacy `/medicine` routes remain available for compatibility.
- Pharmacy catalog validation and business-scoped SKU/barcode uniqueness.
- Create retail outlets and list configured branches.
- List configured source warehouses separately from retail outlets.
- Preserve the legacy `medicines` table and `Medicine` import alias.

### Inventory and stock control

- Initialize inventory for an outlet and product.
- View inventory by business, outlet, or product.
- Adjust stock with explicit movement types.
- Transfer stock between authorized outlets.
- Record and inspect stock movement history.
- Calculate low-stock status using configured reorder levels.
- Use initialized inventory as a fallback when batch stock is unavailable.

### Batch and expiry management

- Add expiry batches with batch number, quantity, outlet, and expiry date.
- List batches for the authenticated business.
- Sales allocate eligible stock in expiry-date order, providing FEFO-like behavior.
- Expiry information is used for stock eligibility and AI expiry reports.
- Batch cost, write-off, immutable allocation ledgers, and complete batch/inventory reconciliation are not yet implemented.

### Sales and invoices

- Create a single-item sale with quantity, outlet, medicine/product, and optional customer.
- Create a multi-item sale with one `items` array containing medicine IDs and quantities.
- Allocate unexpired batches before completing the sale.
- Roll back the complete checkout if any item lacks sufficient stock.
- Create a sale and invoice in one database transaction.
- List scoped sales.
- Support basic customer profiles and customer association.
- Profit reports use the current product cost rather than historical batch cost.

### Reports and analytics

- Revenue summary.
- Sales-count summary.
- Profit summary.
- Outlet performance.
- Top medicines.
- Fast-moving products.
- Reports are scoped to the authenticated business and outlet rules.

### Supply orders

- Admin can send an order to a configured source warehouse.
- Pharmacists can send direct requests for their assigned outlet.
- Pharmacists choose the source warehouse (for example, MedSupply Central or PharmaHub) when sending a stock request.
- Both admin and pharmacist order APIs can create multiple medicine lines in one grouped request.
- Warehouse Managers receive an isolated inbox for their assigned source warehouse.
- Track order lifecycle events and timestamps.
- Move orders through requested/sent, dispatched, arrived, rejected, and cancelled states.
- Require batch number and expiry date when marking an order arrived.
- Admin confirmation adds received stock as a batch to the destination outlet.
- SMS lifecycle notifications are available through the configured webhook.

### AI and operational assistance

- Deterministic, tenant-scoped chat intents for supported metrics such as revenue, sales count, top medicines, expiry, stock, restocking, outlet performance, and margins.
- Random chatbot question suggestions appear in the AI Hub and can be refreshed or clicked to ask immediately.
- Unsupported questions can use a local Ollama fallback.
- Seven-day demand estimates are clearly labeled as insufficient data or a transparent rule-based estimate.
- The selected medicine demand forecast refreshes automatically every hour while the portal is open and visible.
- Replenishment suggestions use stock, reorder levels, demand estimates, and available batch quantities.
- Anomaly detection scans transaction data for unusual values.
- Low-stock notifications can attempt SMS delivery through a provider-neutral webhook.

AI responses are not clinical decisions. Pharmacy staff remain responsible for dispensing and operational decisions.

### Frontend portal

- Single-page dashboard with authentication, navigation, and role-aware UI.
- POS billing counter.
- Medicine and stock views.
- Outlet and customer views.
- Reports and analytics.
- AI operations hub.
- Supply-order workflows.
- In-app low-stock alerts and toast notifications.

## How AI-BOS works

### 1. Request and authentication flow

1. A user signs in through `/auth/login`.
2. The server validates the username and password.
3. A JWT is issued with the user identity and active outlet.
4. Protected API requests send `Authorization: Bearer <token>`.
5. Authentication middleware loads the user and business context from the database.
6. Route-level role and outlet checks enforce access.

The server does not trust a client-supplied business identity for protected operations.

### 2. Tenant and outlet scoping

Business ownership is stored on profiles, users, outlets, products, customers, and inventory-related records. Some legacy sales and batches derive tenancy through their parent product or outlet.

The application applies business and outlet scope in shared helpers and route-level queries. This prevents one business from reading another business's records, but an authorization audit is still incomplete for every legacy endpoint.

### 3. Database and migration flow

1. `backend/app.py` creates the Flask application.
2. The configured database engine is loaded from `DATABASE_URL`, or SQLite is used by default.
3. Startup applies additive migrations and creates missing tables.
4. Pharmacy catalog columns and default MedixCare branches are seeded where required.
5. Route blueprints are registered.
6. The frontend is served from `frontend/index.html`.

Startup migrations are additive and repeatable, but production databases should always be backed up before startup.

### 4. Sale flow

1. An Admin or Pharmacist submits a sale.
2. The server validates the authenticated business and authorized outlet.
3. It finds unexpired batches for the selected product.
4. Batches are ordered by expiry date.
5. The required quantity is allocated.
6. A sale and invoice are committed in one transaction.

The current sale workflow supports one product per request. It does not yet persist a detailed batch allocation ledger or historical COGS.

### 5. Supply-order flow

1. An Admin sends an order to a source warehouse, or a Pharmacist sends a direct request.
2. The order is stored with a lifecycle timeline.
3. A Warehouse Manager sees only orders assigned to their source warehouse.
4. The warehouse moves the order to dispatched and then arrived.
5. The Admin confirms delivery.
6. The received quantity is added as a batch to the destination outlet.

### 6. AI flow

1. The `/ai/chat` route receives a user query.
2. The chat engine detects a supported intent.
3. Supported intents execute tenant-scoped database queries.
4. The response is formatted from the query result.
5. Unsupported or low-confidence questions are sent to a local Ollama fallback with a prompt that forbids inventing private business data.

Demand prediction uses recent sales history to produce a transparent estimate. It is not a validated machine-learning forecast.

## Application workflows

### Admin

- Manage business profile and outlets.
- Register pharmacy staff.
- View reports and AI analytics.
- Send supply orders.
- Confirm warehouse deliveries.
- Review low-stock alerts.

### Pharmacist

- Use the POS sale workflow.
- View assigned-outlet inventory and batches.
- Request stock from a warehouse.
- View permitted reports and AI predictions.

### Warehouse Manager

- View the isolated source-warehouse inbox.
- Dispatch and mark orders arrived.
- Manage warehouse-specific order workflows.

## Project structure

| Path | Purpose |
|---|---|
| `backend/app.py` | Flask entry point, startup migrations, frontend route, and blueprint registration |
| `backend/database.py` | SQLAlchemy engine, session factory, and declarative base |
| `backend/core/` | Shared business profile, product model, routes, and additive migrations |
| `backend/industries/` | Industry interface, registry, metadata routes, and pharmacy module |
| `backend/services/auth_service/` | Registration, login, JWT issuance, users, and role handling |
| `backend/services/inventory_service/` | Products, medicines, outlets, inventory, batches, stock movements, and supply orders |
| `backend/services/sales_service/` | Sales, invoices, customers, and reports |
| `backend/services/ai_service/` | Chat engine, demand prediction, replenishment, anomaly detection, and Ollama integration |
| `backend/services/notification_service/` | Provider-neutral SMS webhook delivery |
| `backend/shared/` | Authentication, role middleware, business context, audit, and logging helpers |
| `frontend/index.html` | Main single-page application |
| `frontend/css/styles.css` | Portal styling and responsive layout |
| `frontend/js/api.js` | REST API wrapper and JWT request handling |
| `frontend/js/app.js` | Frontend workflows, navigation, charts, and UI updates |
| `frontend/js/demo_data.js` | Demo/offline data used by the frontend |
| `tests/` | Isolated SQLite tests for authentication, inventory, migrations, and industry behavior |
| `docs/` | Architecture, feature status, industry module guide, and backup/restore notes |
| `instance/` | Local JWT key and database backup location |

## Technology stack

### Backend

- Python 3.10 or newer
- Flask
- Flask-CORS
- SQLAlchemy
- SQLite by default
- PostgreSQL through `DATABASE_URL`
- PyJWT
- bcrypt
- python-dotenv

### Frontend

- HTML5
- CSS3
- Vanilla JavaScript
- Chart.js
- Browser local storage for authentication/session state

### AI and analytics

- Local Ollama API at `http://localhost:11434`
- `phi3` model configured by the current integration
- scikit-learn
- pandas
- Requests

### Testing

- pytest
- Temporary SQLite databases
- Flask test clients

## Configuration

Copy `.env.example` to `.env` for local environment values.

| Variable | Required | Purpose |
|---|---|---|
| `AI_BOS_JWT_SECRET` | Production | Random signing key with at least 32 characters |
| `AI_BOS_ENV` | No | `development` by default; set to `production` to disable local key generation |
| `DATABASE_URL` | No | SQLAlchemy database URL; defaults to `sqlite:///./pharmacy.db` |
| `AI_BOS_SKIP_DB_INIT` | No | Set to `1` for import-only or test contexts |
| `AI_BOS_ADMIN_PHONE` | For SMS | Admin phone in E.164 format |
| `AI_BOS_SMS_WEBHOOK_URL` | For SMS | Provider-neutral webhook endpoint |
| `AI_BOS_SMS_WEBHOOK_TOKEN` | No | Optional webhook bearer token |

The current Ollama integration uses a fixed URL and model:

- URL: `http://localhost:11434/api/generate`
- Model: `phi3`

No external LLM API key is required for the current fallback.

## Run locally

### 1. Create a virtual environment

```powershell
cd C:\Users\tml\AI-BOS
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 2. Start the application

```powershell
python backend/app.py
```

Open:

```text
http://localhost:5000
```

Development startup creates and reuses a random JWT key at `instance/jwt_secret.key`. Production requires `AI_BOS_JWT_SECRET` and does not generate a local key.

### 3. Optional SMS setup

Copy `.env.example` to `.env`, set `AI_BOS_ADMIN_PHONE` in E.164 format, configure `AI_BOS_SMS_WEBHOOK_URL`, and optionally set `AI_BOS_SMS_WEBHOOK_TOKEN`.

The webhook must accept a `POST` JSON body shaped like:

```json
{
  "to": "+10000000000",
  "message": "AI-BOS notification"
}
```

SMS remains disabled until the required settings are present.

### 4. Optional Ollama setup

Install Ollama, pull `phi3`, and start the local service:

```powershell
ollama pull phi3
ollama serve
```

The local fallback is only used for unsupported chat questions. The deterministic tenant-scoped intents do not require Ollama.

## Main API areas

| Area | Main endpoints |
|---|---|
| Authentication | `/auth/registration-options`, `/auth/register`, `/auth/login` |
| Business | `/business/profile` |
| Industries | `/industries/`, `/industries/<key>` |
| Products | `/products/add`, `/products/all`, `/products/<id>` |
| Legacy medicines | `/medicine/add`, `/medicine/all`, `/medicine/<id>/reorder-level` |
| Outlets | `/outlet/add`, `/outlet/all`, `/outlet/warehouses` |
| Inventory | `/inventory/initialize`, `/inventory/all`, `/inventory/adjust/<product_id>`, `/inventory/transfer` |
| Batches | `/batch/add`, `/batch/all` |
| Sales | `/sales/sell`, `/sales/all` |
| Customers | `/customer/add`, `/customer/all` |
| Reports | `/report/revenue`, `/report/profit`, `/report/sales-count`, `/report/outlet-performance` |
| AI | `/ai/chat`, `/ai/predict/<product_id>`, `/ai/replenishment`, `/ai/anomalies` |
| Supply orders | `/orders`, `/orders/request`, `/orders/<id>/status`, `/orders/<id>/confirm-delivery` |

See [backend/API_DOCS.md](backend/API_DOCS.md) for request and response details.

## Testing

Run the test suite on Windows:

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Run it on macOS/Linux:

```bash
.venv/bin/python -m pytest -q
```

Tests use a temporary SQLite database through `tests/conftest.py`. Set `AI_BOS_SKIP_DB_INIT=1` for import-only or test contexts.

Before a release:

1. Run the complete pytest suite.
2. Back up the target database.
3. Test migrations against a disposable database copy.
4. Validate frontend JavaScript syntax.
5. Exercise authentication, sales, stock receipt, supply orders, and SMS behavior.

## Current limitations

- The current release is pharmacy-first; other industry registry entries are metadata only.
- The current sale flow supports one product per request.
- Batch allocations and historical COGS are not persisted.
- Batch and inventory ledgers are not fully reconciled.
- Purchase orders, supplier invoices, supplier payments, expenses, cash registers, and returns/refunds have no complete workflow.
- Prescription capture and role-gated dispensing are not implemented.
- The AI fallback has no provider abstraction, conversation memory, or controlled action lifecycle.
- The UI contains demo data and legacy labels; not every display or button has been verified against a live API.
- Full authorization review is incomplete for every legacy endpoint.
- A complete regulatory-compliance workflow is not provided.
- No production SMS provider credentials are included.

## Future implementation: multi-business expansion

The main future implementation is to upgrade AI-BOS from a pharmacy-first application into a reusable operating platform for many business types.

Planned industry expansion includes:

- Grocery shops with product categories, units, expiry, batch/lot tracking, and stock thresholds.
- Electrical shops with brand, model, serial number, warranty, specification, and return workflows.
- Clothing stores with size, color, variant, season, SKU, and stock-by-variant support.
- General retail and other shops with configurable product fields, units, tax rules, and reports.
- Industry-specific dashboards, role permissions, inventory rules, reports, and AI prompts.

The multi-business upgrade will be built on the existing shared core:

1. Add industry selection to business onboarding and registration.
2. Define an industry module for each business type with its catalog, units, validation, navigation, capabilities, and workflows.
3. Add industry-specific product attributes without duplicating the shared authentication, tenant, inventory, sales, or reporting services.
4. Support industry-specific variants, serial numbers, expiry/lot tracking, size/color, and other required fields.
5. Add configurable tax, pricing, discount, payment, and reporting rules for each industry.
6. Add industry-aware AI queries and recommendations while keeping business data tenant-scoped.
7. Add industry-specific acceptance tests, demo data, and setup guides.

The existing registry entries for grocery, clothing, electronics, restaurant, and general retail are currently metadata only. They are a starting point, not complete business workflows.

Other documented roadmap work includes:

1. Complete business onboarding and first-outlet provisioning.
2. Unify batch and inventory balances behind one transaction service.
3. Persist immutable batch allocations and historical sale costs.
4. Add supplier purchase orders, goods receipt, invoices, and payments.
5. Add returns/refunds, payment records, expenses, and cash reconciliation.
6. Add prescription capture and pharmacy-specific dispensing controls.
7. Complete a scoped authorization audit for every endpoint and model.
8. Add provider-independent AI tools, usage/audit records, memory controls, and human-approved actions.
9. Add report exports, scheduled reports, and retention controls.
10. Add mobile-responsive UI acceptance tests and complete desktop/mobile workflow validation.
11. Configure a production SMS provider and secure deployment secrets.
12. Add production migration, backup, restore, and rollback procedures.

## Documentation

- [API reference](backend/API_DOCS.md)
- [Source architecture audit](docs/source_architecture.md)
- [Feature status](docs/feature_status.md)
- [Industry module guide](docs/industry_modules.md)
- [Backup and restore](docs/backup_restore.md)

These documents distinguish implemented behavior from planned or blocked work. Use them together with the source code when making changes.
