# AI-BOS API reference

All protected routes require `Authorization: Bearer <token>`. The authenticated business is loaded from the user row; clients cannot choose a business by sending `business_id`. Non-admin users are restricted to their assigned outlet, except warehouse replenishment recommendations, which cover every outlet in that user's business. IDs and quantities are integers in the current legacy inventory API.

## Authentication and business

- `GET /auth/registration-options` — returns the supported pharmacy staff roles and the MedixCare branch list, including branches added by an admin.
- `POST /auth/register` — creates a pharmacy staff account for a selected branch. Requires `username`, `password` (8+ characters), `role` (`admin`, `pharmacist`, or `warehouse`), and `outlet_id`. Warehouse Manager accounts must select a source warehouse (`MedSupply Central` or `PharmaHub`). The server assigns the account to the existing MedixCare pharmacy business and verifies that the selected branch belongs to it.
- `POST /auth/login` — accepts `username`, `password`, and optionally an admin-selected `outlet_id`; returns a JWT and user information.
- Local development startup generates a persistent key in the ignored `instance/jwt_secret.key` file when `AI_BOS_JWT_SECRET` is absent. Production requires the environment secret and does not generate one.
- `GET /business/profile` — read authenticated business profile.
- `PUT /business/profile` — admin only; accepts `business_name`, registered `industry`, and optional `business_description`.

## Industry configuration

- `GET /industries/` — list registered industry keys, categories, units, optional features, and navigation metadata.
- `GET /industries/<key>` — fetch one configuration; returns `404` for unknown keys.

The registration page is currently pharmacy-only. The industry registry endpoint remains for internal configuration compatibility; other categories are not exposed in signup.

## Products

- `POST /products/add` — authenticated; adds a generic product to the current business.
- `GET /products/all` — lists products for the current business.
- `GET /products/<id>` — fetches one current-business product or returns `404`.
- `POST /medicine/add` and `GET /medicine/all` — legacy-compatible pharmacy endpoints.

Example request:

```json
{
  "name": "Paracetamol 500 mg",
  "sku": "MED-001",
  "barcode": "8900000000012",
  "brand_name": "Example Brand",
  "generic_name": "Paracetamol",
  "active_ingredient": "Paracetamol",
  "strength": "500 mg",
  "dosage_form": "tablet",
  "prescription_required": false,
  "manufacturer": "Example Labs",
  "category": "medicine",
  "unit": "tablet",
  "pack_size": 100,
  "strip_size": 10,
  "selling_price": 10,
  "cost_price": 6,
  "mrp": 12,
  "reorder_level": 20
}
```

`name`/`product_name`, `price`/`selling_price`, and `sku`/`product_code` aliases are supported. `cost_price` is required. SKU and barcode are unique within a business when set. Pharmacy-specific fields are optional. `prescription_required` is catalog classification only; prescription capture and role-gated dispensing are not yet implemented.

## Outlets and inventory

- `POST /outlet/add` — admin only; accepts `name`, optional `location`, and `type`.
- `GET /outlet/all` — current business retail outlets only (legacy behavior may create default outlets if none exist). Source warehouses are excluded.
- `GET /outlet/warehouses` — admin and pharmacist; lists the two configured source warehouses (`MedSupply Central` and `PharmaHub`) for order creation.
- `POST /inventory/initialize` — admin/warehouse/pharmacist; requires `outlet_id`, `product_id`, optional `quantity`, `reorder_level`.
- `GET /inventory/all`, `/inventory/summary`, `/inventory/low-stock` — business/outlet-scoped stock.
- `GET /inventory/product/<id>`, `/inventory/outlet/<id>` — scoped inventory lookups.
- `PUT /inventory/adjust/<product_id>` — admin/warehouse/pharmacist; requires positive `quantity`, `outlet_id`, and `movement_type` (`ADJUSTMENT_IN` or `ADJUSTMENT_OUT`).
- `POST /inventory/transfer` — admin/warehouse; requires `product_id`, `source_outlet_id`, `target_outlet_id`, and positive `quantity`.
- `GET /inventory/movements` and `/inventory/movements/<product_id>` — scoped movement history.
- `POST /batch/add`, `GET /batch/all` — create/list expiry batches. Batch receipt is not yet connected to inventory and purchase receipt services.

## Sales and reports

- `POST /sales/sell` — admin/pharmacist; accepts `outlet_id`, optional `customer_id`, and either the legacy `medicine_id` + `quantity` fields or a multi-item `items` array. Each item requires an integer `medicine_id` and positive integer `quantity`. Duplicate medicine IDs are merged. It allocates eligible batches by earliest expiry, creates one sale row per item with a shared transaction ID, and creates one invoice in one database transaction. A stock failure for any item rolls back the entire checkout.
- Multi-item request example:

```json
{
  "outlet_id": 1,
  "customer_id": 4,
  "items": [
    {"medicine_id": 10, "quantity": 10},
    {"medicine_id": 11, "quantity": 5},
    {"medicine_id": 12, "quantity": 20}
  ]
}
```

The response invoice contains an `items` array with each medicine, quantity, unit price, line total, and remaining stock. Legacy single-item response fields remain available for compatibility.
- `GET /sales/all` — scoped sales list; optional `outlet_id` filter.
- `GET /report/revenue`, `/report/profit`, `/report/sales-count`, `/report/outlet-performance`, `/report/top-medicines`, `/report/fast-moving` — current sales summaries for Admin and Pharmacist. Warehouse managers cannot access outlet sales reports. Profit uses the current product cost and is not historical batch COGS.

## AI

- `POST /ai/chat` — admin only. Accepts `{ "query": "..." }` and answers supported business questions using scoped backend calculations. Other questions may use the configured LLM fallback and are general guidance, not grounded business data.
- `GET /ai/predict/<product_id>` — admin/pharmacist; optional `outlet_id`. Returns an insufficient-data status or a clearly labeled 7-day estimate weighted toward recent sales, using up to 28 days of history.
- `GET /ai/replenishment` — pharmacy roles; returns destination outlet, available stock, stock target, and suggested supply quantity based on non-expired batch quantity (or initialized inventory when there are no batches), product minimum/reorder level, or available 7-day demand estimate. It does not create purchase orders.
- `POST /ai/low-stock-notifications` — admin only; returns current low-stock alerts and attempts SMS through the configured provider webhook. SMS remains disabled until its endpoint and token are configured.
- `GET /ai/anomalies` — admin only.

## Supply orders

- `GET /orders` — admin, Warehouse Manager, or Pharmacist. Admin sees all business orders, Warehouse sees the persistent inbox, and Pharmacist sees only that outlet's orders.
- Warehouse Manager inboxes are isolated by the source warehouse assigned to their login outlet. Admin orders sent to MedSupply Central or PharmaHub appear only to the manager logged into that source warehouse. Direct pharmacist requests are visible to every warehouse manager.
- `POST /orders` — admin sends a new order to the Warehouse Manager. Requires `outlet_id`, `source_outlet_id` for a configured warehouse, optional `message`, and either the legacy `medicine_id` + `quantity` fields or a multi-item `items` array. Source warehouse is informational for new-stock receipt; confirmed delivery adds the received batch to the destination.
- `POST /orders/request` — pharmacist sends a request for their assigned outlet. The UI requires `source_outlet_id` to select MedSupply Central, PharmaHub, or another configured warehouse. The API also accepts omitted `source_outlet_id` for legacy direct requests, which remain visible to every warehouse manager. It accepts the same legacy fields or a multi-item `items` array.
- Multi-item order example:

```json
{
  "outlet_id": 1,
  "source_outlet_id": 2,
  "items": [
    {"medicine_id": 10, "quantity": 20},
    {"medicine_id": 11, "quantity": 15}
  ],
  "message": "Please send both medicines together."
}
```

Each item becomes a separate supply-order row with the same `group_id`. The response includes `order` for compatibility and `orders` for all lines. Warehouse status and Admin delivery confirmation operate on each line, allowing the warehouse to handle mixed shipments item by item.
- `PATCH /orders/<id>/status` — Warehouse Manager delivers an order by moving it directly from `requested`/`sent` to `dispatched`, then to `arrived`, or rejects it. An ISO 8601 timezone-aware ETA can be supplied. Marking arrived requires `batch_number` and `expiry_date`.
- `POST /orders/<id>/confirm-delivery` — Admin only. Adds that line's received quantity as a batch to the destination outlet and makes it sellable only after confirmation.
- `POST /orders/<id>/cancel` — Admin only.
- Every order records a tracking timeline. Admin receives SMS lifecycle notifications through `AI_BOS_SMS_WEBHOOK_URL`; `AI_BOS_ADMIN_PHONE` must be in E.164 format.

## Migrations

Startup applies additive, repeatable migrations and creates missing tables. The pharmacy catalog migration adds nullable catalog columns and a business-scoped barcode index to the legacy `medicines` table. Back up the target database first. No migration has been run against the checked-in/user-modified `pharmacy.db` during this implementation.

## Not yet available

Supplier purchase orders, supplier invoices and payments, multi-line sales, returns/refunds, cash registers, expenses, customer analytics, business onboarding, AI memory/actions, scheduled report exports, and external provider setup do not have production API workflows in this version. Stock can be received as a batch. See `docs/feature_status.md`.

### Low-stock SMS webhook configuration

Copy `.env.example` to `.env`, set `AI_BOS_ADMIN_PHONE` in E.164 format, and configure `AI_BOS_SMS_WEBHOOK_URL` plus optional `AI_BOS_SMS_WEBHOOK_TOKEN`. The webhook must accept `POST` JSON shaped as `{"to":"+...","message":"..."}` and return a successful 2xx response. The SMS provider is deployment-selected; no provider credentials are included in the repository.
