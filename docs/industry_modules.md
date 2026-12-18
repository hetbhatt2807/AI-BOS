# Adding an AI-BOS industry module

Industry modules add business-specific configuration over shared business, product, inventory, sales, reporting, and AI services. They should not fork authentication or maintain a separate stock ledger.

## Interface

Implement `IndustryModule` from `backend.industries.base.config` with an `IndustryConfig` containing:

- a stable `key` used by `BusinessProfile.industry`;
- display name, product categories, and units;
- optional capabilities such as expiry, serial, size/color, or recipe tracking;
- navigation identifiers;
- `validate_product(attributes)` for industry-owned validation.

Register the module in `backend/industries/__init__.py`. The API exposes registered metadata at `/industries/` and `/industries/<key>`. Business profile updates reject unregistered keys, and product creation calls that module's validator.

## Practical steps

1. Add a module under `backend/industries/<key>/` and keep its rules local to that module.
2. Define fields and validation. Add shared database columns only when more than one workflow needs them; otherwise prefer a versioned industry-attribute model or JSON extension with explicit validation.
3. Register it and add isolated tests for metadata, validation, and existing shared flows.
4. Add industry-specific API/service logic through shared inventory and transaction services.
5. Update UI navigation based on configuration only after those routes work.

The grocery, clothing, electronics, restaurant, and general retail entries currently demonstrate registration metadata only. They do not yet implement category workflows or product-specific storage.
