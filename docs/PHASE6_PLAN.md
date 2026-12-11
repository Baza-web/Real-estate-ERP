# Phase 6 Plan — Construction cost control, Channel Partner commissions, Sales KPIs, Unit QR codes

Four independent modules, prioritised by the business (in this order): construction
cost control (BOQ/Progress Claims), a Channel Partner commission ledger, Sales Executive
targets/KPIs, and QR codes for units. Each ships on its own — code → demo data → tests →
lint → migrate → `bench execute prime_estate.demo.setup` → run tests → browser-check →
commit → push — same discipline as every prior phase. Two explicitly out of scope for
this phase (confirmed with the business): WhatsApp lead intake, and a post-handover
snag-list/repairs tracker.

## 6a. Construction cost control (BOQ / Progress Claims)

`docs/BUILD_PROMPT.md` section 4.7 and `docs/PHASE5_PLAN.md`'s "why this doesn't have to
wait" both flag this as the real source Phase 5's `cost_incurred_to_date()` should read
from, instead of a hand-posted Journal Entry standing in for it. New module:
**Construction** (`prime_estate/construction/`).

**Scope discipline, stated explicitly**: section 4.7's full table also lists Material
Request/RFQ/Supplier Quotation/Purchase Receipt/Stock Entry/warehouse-per-site — full site
procurement and stores logistics. None of that is needed to get real cost data into the
GL with the Building dimension, which is the only thing Phase 5 actually depends on. This
sub-stage builds exactly enough to replace the hand-posted-JE stand-in: a budget (BOQ) to
measure against, and a certified-claim-to-GL path (Progress Claim → Purchase Invoice) that
needs zero changes to `services/revenue.py` — the existing `is_construction_cost` Account
flag and Building Accounting Dimension already pick it up. Full procurement/stores is left
for whoever actually runs site logistics day-to-day; nothing here blocks adding it later.

- **`Cost Code`** — tree doctype (`is_group`), scoped to a `Building`: `code`, `description`,
  `parent_cost_code`. The WBS breakdown 4.7 asks for.
- **`BOQ Item`** — child table of a new **`Bill of Quantities`** doctype (one per Building,
  revisable like `Project Cost Estimate`: `effective_from` + `_latest()`): `cost_code`,
  `description`, `unit_of_measure`, `quantity`, `rate`, `amount` (fetched product, read-only).
  `services/construction.py: get_boq(building, as_of=None)` — the `_latest()` lookup,
  mirroring `revenue.get_cost_estimate()`.
- **`Variation Order`** — a dated adjustment against one `Cost Code` (`building`, `cost_code`,
  `effective_from`, `revised_quantity`, `revised_rate`, `reason`); append-only history, same
  as a BOQ revision, never edits a prior BOQ Item in place. `services/construction.py:
  current_budget(building, cost_code, as_of=None)` — BOQ amount plus every Variation Order
  on/before `as_of` for that cost code.
- **`Progress Claim`** — submittable: `building`, `cost_code`, `contractor` (Supplier),
  `period_end_date`, `certified_value`, `retention_percent`, `retention_held` (computed),
  `advance_recovery`, `net_payable` (computed). `services/construction.py:
  submit_progress_claim(progress_claim)` creates a Purchase Invoice for `contractor` for
  `net_payable`, posts `retention_held` to a Retention Payable account (new Company field,
  same lazy get-or-create pattern as Phase 5's revenue accounts), and sets the Building
  Accounting Dimension on every GL line — so once finance flags the expense account
  `is_construction_cost` (5b, already built), `cost_incurred_to_date()` picks this up with
  **no changes to Phase 5's code**, exactly as `PHASE5_PLAN.md` promised.
- **`Retention Release`** — submittable: `progress_claim` (link), `release_amount`,
  `release_date`. `services/construction.py: release_retention(doc)` posts a reversing
  Journal Entry (Debit Retention Payable, Credit the contractor's payable) — never a direct
  ledger edit.
- **Commitment Register** (Query Report, not a new persistent doctype — a report is enough
  for "a view over POs/subcontracts per cost code" and keeps this from growing unflagged
  state): per Cost Code — `Original budget` (BOQ) | `Revisions` (Variation Orders) |
  `Current budget` | `Committed` (submitted, non-cancelled Purchase Orders/Purchase
  Invoices tagged to that cost code) | `Actual` (GL, reusing 5b's `is_construction_cost`
  query filtered to this cost code) | `Variance` — the exact column set 4.7 specifies.

## 6b. Channel Partner commission ledger

`Channel Partner` has existed since Phase 2b as a flat record (`commission_type`,
`commission_rate`/`commission_amount` as the partner's *default* terms) with no controller
logic (`channel_partner.py` is a bare `pass`) and no per-sale tracking. `Unit Booking`
already carries a `channel_partner` link field, unused downstream. This sub-stage is Baza
Boutique's "Brokers & Memos" equivalent: a real commission ledger, not just a rate on file.

- **`Commission Entry`** — one per `Sale Contract` that has a channel partner, created
  automatically, never by hand: `channel_partner`, `sale_contract`, `unit` (fetched),
  `basis_amount` (the contract's `agreed_price`), `commission_type`/`commission_rate`/
  `commission_amount` **snapshotted at creation** from the partner's current terms (never a
  live lookup — a partner's rate changing later must not rewrite a past contract's
  commission, same "dated config, never silently reread" discipline as `sri_lanka/rates.py`
  and `Project Cost Estimate`), `computed_amount`, `status` (`Pending` → `Approved` →
  `Paid`), `payment_entry` (link, set on `Paid`).
- **`services/commission.py`**:
  - `create_commission_entry(sale_contract)` — called from `services.sale_contract.py:
    on_submit()` (a new call alongside the existing Revenue Contract creation), only when
    the contract's unit's originating Unit Booking has `channel_partner` set; a no-op
    otherwise. House style: this is the only place a Commission Entry is ever created.
  - `approve(commission_entry)` / `mark_paid(commission_entry, payment_entry)` — the only
    paths that ever change `status`; `mark_paid` posts a Journal Entry (Debit Commission
    Expense, Credit the partner's payable / Credit Bank if paid directly) and requires
    `status == "Approved"` first.
  - New Company custom fields: `commission_expense_account`, `commission_payable_account`
    (lazy get-or-create, same pattern as Phase 5).
- On Sale Contract cancellation: mirror the existing Unit Booking gotcha already in
  `CLAUDE.md` — `on_cancel()` must explicitly void any `Pending`/`Approved` (never `Paid`)
  Commission Entry for that contract, not leave it dangling the way a cancelled contract
  currently leaves its Unit Booking.
- **Commission Ledger** (Query Report): per partner — earned to date, paid to date,
  outstanding, grouped by project.

## 6c. Sales targets / KPIs

- **`Sales Target`** — one record per `sales_executive` (User) per `period` (Month, e.g.
  `2026-12`), optionally scoped to a `development_project`: `target_amount` and/or
  `target_units`. A plain per-period record, not a `_latest()`-lookup doctype — unlike a
  rate, a missed target for March doesn't get superseded by April's, both stand on their
  own.
- **`services/sales_kpis.py: actual_for_period(sales_executive, period, development_project=None)`**
  — sums submitted (non-cancelled) `Sale Contract.agreed_price` where the contract's Sales
  Executive matches and its submission date falls in `period`, optionally filtered to one
  project. Returns `{"target_amount", "actual_amount", "target_units", "actual_units",
  "pct_of_target"}` — `pct_of_target` is `None` (never a guessed 0%) when no target exists
  for that executive/period yet, same "never a guessed default" discipline as `sunlight.py`.
- **Sales Target vs Actual** (Query Report): a plain report, deliberately **not** a new
  custom desk Page — `CLAUDE.md`'s `frappe.ui.Page` gotcha from Phase 4c (the
  `page.body`/`page.main` re-render trap) is a real risk a simple report doesn't carry, and
  nothing here needs the interactivity a custom page would add over a standard report +
  Number Card.

## 6d. QR codes for units

- `pyqrcode` is already present in this bench's own virtualenv (a transitive Frappe
  dependency, used for 2FA setup) — no new dependency to add, consistent with house style.
- **`services/unit_qr.py: generate_unit_qr(unit)`** — builds the payload URL from the
  unit's Development Project `slug` (the public Explorer route, reusing the existing
  guest-data boundary in `services/explorer.py:public_unit()` — the QR never points at an
  authenticated desk page), renders an SVG via `pyqrcode`, and attaches it to the Property
  Unit as a File (same approach `services/unit_media.py` already uses for gallery items).
  For a unit that isn't `published`/doesn't resolve via `public_unit()` yet (e.g. still
  `Draft`), returns `None` rather than generating a QR that 404s for a guest who scans it.
- Desk UI: a "Generate QR Code" button on the Property Unit form (`public/js/
  property_unit.js`, extending the existing Phase 4c dashboard-block pattern) showing the
  QR inline once generated, for printing onto a show-flat/unit signage.
- Buyer-side link: once a unit has a `Sale Contract`, the same QR's target URL gains a
  `?contract=` query param the public Explorer route reads to also surface that specific
  buyer's contract/payment status (still guest-safe: only ever by the contract's own
  unguessable name, never a listing of other buyers) — reusing `services/portal.py`'s
  existing "a buyer's own data only" rule rather than inventing a new boundary.

## Test plan

- 6a: `get_boq()`/`current_budget()` pick the latest `effective_from` on/before `as_of`,
  never a future one; `submit_progress_claim()` posts retention correctly and the resulting
  GL entries are picked up by Phase 5's unchanged `cost_incurred_to_date()` with no code
  changes there; Commitment Register's `Committed` column excludes cancelled/draft POs;
  `Variance` matches hand-computed `current_budget - Actual`.
- 6b: commission amount is computed from the partner's rate **at contract submission**,
  not a later rate change; `create_commission_entry` is a no-op when the booking has no
  channel partner; `mark_paid` refuses a `Pending` entry (must be `Approved` first);
  cancelling the Sale Contract voids a `Pending`/`Approved` Commission Entry but never a
  `Paid` one.
- 6c: `actual_for_period` sums only submitted, non-cancelled contracts within the period;
  `pct_of_target` is `None` (not 0) when no target exists yet for that executive/period.
- 6d: `generate_unit_qr` returns `None` for a unit that wouldn't resolve via
  `public_unit()`; a generated QR's embedded URL actually resolves through the guest-data
  boundary; the contract-status query param never leaks another buyer's data.
