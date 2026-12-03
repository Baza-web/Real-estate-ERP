# Buyer Portal Plan

## Why this isn't called "Phase 2"

The master prompt's own status table already names Phase 2 "Sales Console for agents (hold,
reserve, quote)" — a staff-facing screen built on top of Phase 1's `unit_status` API. This
buyer portal (a logged-in buyer seeing their own profile, payment plan, and purchases) is a
separate, later-requested initiative, not that. To avoid two different things both claiming
"Phase 2," this is tracked as its own named plan (`docs/BUYER_PORTAL_PLAN.md`), not slotted
into the master prompt's phase sequence. It can be renumbered/resequenced on request.

## Scope

A buyer who has a confirmed purchase can log in and see, read-only:

1. Their own profile (name, email, phone) — reuse Frappe's stock `/me` page, no new code.
2. Which Property Unit(s) they've bought/reserved, with that unit's current status (Reserved /
   Booked / Agreement Signed / Registered / Handed Over), read live from the same
   `Property Unit.status` Phase 1 already maintains.
3. Their payment plan per unit: down payment, installment schedule, amounts paid vs.
   outstanding.

No payment collection, no buyer self-service actions (can't cancel, can't change their own
status, can't edit the plan) — this phase is strictly a view. Primelands.lk, the reference
tenant, has no such portal at all today (confirmed by browsing it live): no login, no "my
account," payment plans are a static two-line summary on the project page, KYC is a downloadable
PDF form. This is a real differentiator over the reference tenant, not a feature to copy from
them.

## ERPNext reuse vs. new (researched from actual Frappe/ERPNext source, not memory)

| Need | Reuse | New |
|---|---|---|
| Buyer identity | ERPNext `Customer` + `Contact` | — |
| Scoping what a buyer sees to only their own documents | `Portal User` child table on `Customer` (`erpnext/.../portal_user.json`) + `erpnext/controllers/website_list_for_contact.py`'s `has_website_permission`, already wired via `erpnext/hooks.py` for Sales Order/Sales Invoice/etc. | — |
| Buyer login | Frappe's stock `/login` (Website User) | — |
| Profile page | Frappe's stock `/me` | — |
| One purchase = one record | `Sales Order` | `property_unit` Link field on it (see below) |
| Down payment + fixed monthly installments | `Payment Schedule` child table (`payment_amount` is a plain Currency, not forced to be percentage-of-total — fits a fixed-amount real-estate plan directly) + `Payment Terms Template` | — |
| Paid/outstanding tracking | Standard `Payment Entry` reconciliation against the Sales Order/Invoice (`paid_amount`/`outstanding` on `Payment Schedule` update automatically) | — |
| Full payment-schedule view | `/orders/<name>` (`erpnext/templates/pages/order.py`), which renders the doc's print format | A small print format (or the stock one is probably fine to start) |
| Billable line amount per product type | ERPNext `Item` | One `Item` per `Project Product` (new field `Project Product.item`, get-or-created) |
| Linking a new buyer's login to their existing Customer | — (self-serve signup does *not* auto-link; this is the one real gap the research found) | `services/portal.py::grant_portal_access()` |
| A combined "my units + payment status" overview | — (nothing in ERPNext joins Payment Schedule to a non-stock "unit" concept) | One new `www` page, `/my-units` |

No ERPNext core files are modified. `Sales Order.property_unit` is a Custom Field (same
mechanism as Phase 1's `Company.company_type`), shipped via `fixtures`.

## Design decisions

- **One unit per Sales Order.** A buyer purchasing two units gets two Sales Orders. Simpler to
  query/validate/display than a multi-unit order; revisit only if a real bulk-investor buyer
  case shows up.
- **`property_unit` lives on the Sales Order header**, not on Sales Order Item — the natural
  reading of "what this order is for," and this phase doesn't need per-line unit granularity.
- **Validation (via `doc_events` hook on Sales Order, not core edits):** when `property_unit` is
  set, reject the save if another *non-cancelled* Sales Order already references the same unit —
  prevents double-selling a unit at the data level. This does **not** touch
  `Property Unit.status` — that stays governed exclusively by `services/unit_status.transition()`,
  unchanged.
- **Portal access is staff-granted, not self-serve signup.** A buyer doesn't create their own
  account from a public signup form (that would create an orphan User with nothing to link to).
  Instead, a "Grant Portal Access" whitelisted button on the Sales Order (desk-side, staff only)
  calls `services/portal.grant_portal_access(sales_order)`, which: finds-or-creates a `Contact`
  on the `Customer`, finds-or-creates a `User` with `send_welcome_email=1` (Frappe's own
  set-password invite flow — not a password we choose), adds that `User` to the `Customer`'s
  `Portal Users` child table, and ensures the `Customer` role. Idempotent — calling it twice on
  the same Sales Order/Customer is a no-op the second time.
- **`/my-units` returns a deliberately curated payload**, mirroring Phase 0/1's
  `services/explorer.public_unit` discipline for the public explorer: no internal notes, no
  other buyers' data, no cost-basis/internal pricing fields — just unit identity, status,
  project name, and the payment summary (total / paid / outstanding) computed from that order's
  `Payment Schedule` rows.
- **Styling scope is deliberately small.** Only `/my-units` gets Prime Estate's black/gold
  styling (reusing `prime_estate/public/css/prime_estate.css`). `/login`, `/me`, and
  `/orders/<name>` stay stock Frappe/ERPNext portal styling this phase — reskinning every stock
  portal page is a separate, later polish task, not blocking the actual feature.
- **No payment gateway.** ERPNext's `Payment Request`/gateway hook on the order page exists and
  could let a buyer pay an installment online later, but nothing in the buyer's literal request
  ("see payment plans and what he's bought") asks for that — out of scope here.

## New/changed fields

- **`Sales Order.property_unit`** — turns out this field already exists: Phase 1's "Property
  Unit" Accounting Dimension (`patches/v1_0/create_accounting_dimensions.py`) makes ERPNext's
  own accounting-dimension machinery auto-generate a `property_unit` Link field on Sales Order
  (and every other dimension-enabled transaction doctype). Nothing new to add; this plan reuses
  it as-is instead of shipping a second, conflicting Custom Field under the same fieldname.
- **`Project Product`** (own doctype, real field): `item` (Link, Item) — get-or-created the
  first time a Sales Order needs to bill that product type.

## Hooks

- `doc_events["Sales Order"]["validate"]`: `prime_estate.services.portal.validate_sales_order` —
  the one-unit-one-active-order check above.

## New files

- `prime_estate/services/portal.py`: `grant_portal_access(sales_order)`, `my_units(user)`
  (the curated payload for the portal page), `_get_or_create_item_for_product(project_product)`.
- `prime_estate/www/my-units/index.py` + `index.html`: logged-in-only (`frappe.session.user ==
  "Guest"` → redirect to `/login?redirect-to=/my-units`), black/gold styled, lists the buyer's
  units/status/payment summary from `services.portal.my_units`, each linking out to the stock
  `/orders/<name>` page for the full schedule.
- A "Grant Portal Access" custom button on the `Sales Order` desk form (client script,
  `prime_estate/public/js/sales_order.js` or a `Client Script` fixture) calling
  `portal.grant_portal_access` via `frappe.call`.

## Patches

None needed — this is all new fields/buttons on existing data, nothing to backfill (no
pre-existing Sales Orders reference Property Units yet).

## Risks / open questions for the owner

- The welcome-email invite flow needs outgoing email configured on each tenant site to actually
  deliver the set-password link — an environment/ops concern, not a code gap.
- `has_website_permission` scoping for Sales Order is ERPNext's own long-standing mechanism;
  this phase trusts it rather than re-implementing visibility scoping, but it's worth a
  deliberate test (buyer A's portal never shows buyer B's order) rather than just trusting the
  framework by assertion.
- If a buyer ever needs to pay online through the portal, that's Payment Request/gateway
  integration — flagged as explicitly out of scope, not forgotten.

## Test plan

- `grant_portal_access`: creates Contact + Website User + Portal User row + Customer role;
  calling it again on the same order is a no-op (no duplicate Contact/Portal User rows).
- Sales Order validation: a second non-cancelled Sales Order on an already-sold unit is
  rejected; a *cancelled* order on that unit doesn't block a new one.
- `my_units(user)`: returns only that user's own units (via their Customer's Portal Users), and
  never includes another buyer's data, internal notes, or internal cost fields — direct test of
  the curated-payload discipline, mirroring `test_internal_notes_are_never_in_the_public_payload`.
- Payment summary (paid/outstanding) matches the sum of the order's `Payment Schedule` rows.
- `/my-units` redirects a guest to `/login`.
