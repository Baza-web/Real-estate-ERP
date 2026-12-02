# Phase 1 build prompt: Foundation

> Paste everything below the line into Claude Code, opened in this repository (`Baza-web/Real-estate-ERP`).
> Before you start: review and merge PR #1 (Phase 0) into `main`.

---

You are continuing the **Prime Estate** ERP: a Frappe app (`prime_estate`) on **ERPNext v16** for a Sri Lankan real estate developer. Read these first, in this order:

1. `docs/BUILD_PROMPT.md`: the full specification. Its rules in Section 0 apply to everything you do.
2. `docs/PHASE0_PLAN.md` and `README.md`: what Phase 0 built and how.
3. `design-system/prime-estate/MASTER.md`: the visual rules for any client-facing screen.
4. The existing code in `prime_estate/`, especially `services/pricing.py`, `services/explorer.py`, `estate_catalogue/doctype/property_unit/` and `tests/`.

## Where the project stands

Phase 0 is done and merged. It delivered the **Estate Catalogue** module:

- Development Project, Project Product, a **minimal** Property Unit, Amenity, and the Project Gallery with media processing and a channel-aware picker.
- Public project pages (`/projects`, `/projects/<slug>`) in the black-and-gold design system.
- A live **3D explorer** (`/explore/<slug>`): towers, plots or villas generated from units, cinematic rendering, unit panel, 3D furnished floor plans with walk-through, availability polled every 15 seconds.
- 29 passing integration tests, ruff clean, GitHub Actions CI.

Known Phase 0 shortcuts that Phase 1 must replace:

- Property Unit `status` is a plain field anyone with write access can edit.
- There are no holds, so two agents can sell the same unit.
- Units have `building` and `floor` as free text and a number, not linked records.
- There is no Sri Lankan accounting, tax or payroll configuration.
- The explorer polls for changes; it has no push updates.

## Phase 1 goal

Make the unit the **controlled, audited core** of the ERP, and lay the Sri Lankan accounting foundation that Phase 2 (selling) and Phase 4 (finance) build on. Do not start Phase 2 work (pricing engine, CRM, bookings, contracts, collections).

## Scope

### 1. Structure: Building and Floor
- New DocTypes `Building` (project, name, type Tower/Block/Phase, floors count, sort order) and `Floor` (building, number, label).
- Property Unit gets Link fields to both. Write a **patch** that migrates existing units from the free-text `building` and numeric `floor`, creating the records it needs. Keep the old values readable until the patch has run, then remove the old fields.
- Update `services/explorer.py`, `demo.py` and the tests to use the new links. The explorer's public payload must keep its current shape so `explorer.js` keeps working.

### 2. Unit status machine
- Statuses: `Available → Held → Reserved → Booked → Agreement Signed → Registered → Handed Over`, plus `Blocked` and `Cancelled → Available`.
- `status` becomes read-only on the form. Changes go **only** through whitelisted functions in `prime_estate/api/unit.py` (for example `hold`, `release`, `reserve`, `book`, `block`, `unblock`, `cancel`), each checking the caller's role and that the transition is allowed. A `before_save` guard rejects any direct edit, including through `frappe.db.set_value` paths you control, imports and the REST API.
- Define the allowed transitions and which roles may perform each in one table in code, and document it.
- Form buttons on Property Unit for the transitions the current user may perform, each asking for a reason where the spec requires one.

### 3. Atomic holds
- New DocType `Unit Hold` (unit, held by, for customer or lead as free text for now, reason, expires at, status Active/Released/Expired/Converted).
- Taking a hold locks the unit row (`for_update=True`) inside one transaction and is guarded by a Redis lock. One active hold per unit.
- Default hold length comes from a setting (48 hours). A scheduled job (every 5 minutes) expires overdue holds and returns the unit to Available.
- **Test:** 50 concurrent hold attempts on one unit produce exactly one success.

### 4. Audit trail
- New DocType `Unit Status Log`: unit, from status, to status, action, user, timestamp, reason, reference document. Insert-only: no role can edit or delete rows, and the test suite proves it.
- Every transition writes exactly one log row in the same transaction.
- Turn on version tracking for price and status fields on Property Unit and Project Product. Add a timeline section on the unit form that shows the log.

### 5. Realtime availability
- Each transition publishes a `unit_status` realtime event carrying only the public payload from `services/explorer.py` (folded status, price only when Available).
- `explorer.js` subscribes when a socket is available and keeps the 15-second poll as the fallback. Guests must never receive internal statuses, hold owners or reasons.

### 6. Sri Lanka regional foundation
New module **Sri Lanka**. Every rate and threshold is a dated setting (`effective_from`), never a constant in code.

- `LK Tax Setting`: VAT rate and registration thresholds, SSCL rate and threshold, WHT rates, stamp duty slabs.
- `LK Payroll Setting`: EPF employee and employer percentages, ETF percentage, APIT slabs and relief.
- `Foreign Ownership Rule`: block freehold land for foreign buyers, require inward remittance for condominium purchases, BOI visa tiers.
- Fixtures: a Sri Lankan chart of accounts template for a developer (including Customer Advances / Contract Liability, Retention Payable, Contract Asset, VAT and SSCL control accounts), Sales and Purchase tax templates, and the 25 districts as master data.
- A helper `prime_estate.sri_lanka.rates.get(setting, on_date)` that returns the row in force on a date, with tests for date boundaries.
- Seed the settings with the values below, each marked **"Unverified: confirm with a tax adviser"** in its description. Do not present them as confirmed anywhere.

| Setting | Starting value to confirm |
|---|---|
| VAT | 18%; registration threshold Rs. 60 million a year |
| SSCL | 2.5% of liable turnover; threshold Rs. 36 million a year from 1 July 2026 |
| EPF | 8% employee, 12% employer |
| ETF | 3% employer |
| APIT relief | Rs. 150,000 a month |
| Stamp duty on transfers | 3% on the first Rs. 100,000, 4% on the balance |

### 7. Accounting dimensions
- Create ERPNext **Accounting Dimensions** `Property Unit` and `Building` on install, so later phases can post every GL entry against a unit. Make the setup idempotent and cover it with a test.

### 8. Roles and workspaces
- Add the roles from `BUILD_PROMPT.md` Section 8 that Phase 1 needs: Sales Manager, Sales Agent, Project Manager, Legal Officer, Finance Manager, Director. Keep Estate Catalogue Manager and Creative.
- Permission matrix for every Phase 1 DocType, with tests for at least: an agent can hold but not block; only a manager can release someone else's hold; Creative cannot change any status.
- Workspaces: extend Estate Catalogue with Buildings, Floors, Holds and the Status Log; add a small **Sri Lanka Setup** workspace.

### 9. Demo data and tests
- Update `prime_estate.demo.setup` so the demo projects have Building and Floor records, a few active and expired holds, and a status history.
- Tests for everything above. The existing 29 tests must still pass. Target: no test relies on editing `status` directly.

## How to work

1. **Plan first.** Before any code, write `docs/PHASE1_PLAN.md` with: the DocType list and ERD (Mermaid), the transition and role table, the patch plan for existing units, the hooks and scheduled jobs, and the risks. Stop and wait for my approval.
2. Then build on a branch named `phase-1`, in small commits, in the order of the scope list.
3. Follow the existing conventions: tabs, `ruff check` and `ruff format` clean, services in `prime_estate/services/`, tests in `prime_estate/tests/`, no changes to Frappe or ERPNext core.
4. When done: `bench migrate`, reload the demo, run `bench --site <site> run-tests --app prime_estate`, confirm CI is green, update `README.md`, and open a pull request to `main` that lists what was built, what was verified and what is deferred.
5. Tell me plainly about anything you could not verify or had to leave out.

## Out of scope for Phase 1

Pricing engine and price lists, CRM and leads, bookings and sale contracts, payment plans, invoices and receipts, customer portal, construction, payroll runs, land and legal records, Creative Hub, and replacing the generated 3D model with architect files. These belong to Phases 2 to 7.
