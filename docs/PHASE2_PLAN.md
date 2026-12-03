# Phase 2 Plan — Sell

The master prompt's phase table (`docs/BUILD_PROMPT.md` Section 11, item 2) names Phase 2
**"Sell"**: *"pricing engine & workflows, holds, CRM sources & routing, site visits, booking,
Sale Contract, plan templates, invoices/receipts, reminders, gateways, customer portal v1, 2D
floor-plan viewer + Plan Mapper."*

Holds (4.2) are already done in Phase 1. A first slice of "customer portal v1" (a buyer's own
units/status/payment plan) was already built as `docs/BUYER_PORTAL_PLAN.md`, deliberately kept
separate from this phase number to avoid two different things both being called "Phase 2" (see
that doc). What's left of "customer portal v1" here — pay now, documents, OTP login — is folded
into the sub-stages below where it naturally depends on something this phase builds (a Sale
Contract to show documents for; a Sales Invoice to pay).

This is the single biggest phase in the whole build prompt. Building all of it in one
unreviewable pass would be worse than useless, so it's broken into ordered sub-stages, each
shippable (tests/lint/migrate/demo/browser-check) on its own, in the dependency order below.
Later sub-stages build on earlier ones (Sale Contract needs a real price and a Payment Plan
Template; invoices need a Sale Contract).

## Sub-stages

**2a. Pricing engine (4.3).** `Unit Price List` (versioned, effective-dated, workflow-approved),
`Unit Price Rule` (base rate/sq ft or /perch per Project Product, floor-rise per floor, view/
corner/parking premiums, phase escalation), `Unit Price Quote` (a snapshot, with validity and an
approval-gated discount). `services/pricing.py` gains the actual compute function;
`Property Unit.list_price` becomes computed from the active price list instead of Phase 0's
hand-typed placeholder, recomputed on rule/unit change with a bulk re-price-with-preview action.
**Built first** — every later sub-stage (quote builder, booking, Sale Contract, invoices) needs
a real price, not a placeholder.

**2b. Sales pipeline scaffolding.** `Site Visit`, `Channel Partner`, `Unit Booking` (KYC +
booking fee via Payment Entry), `Payment Plan Template` (wraps ERPNext's `Payment Terms
Template` with named types: Down-payment + monthly, Date-based, Construction-milestone-linked,
"1% monthly interest-free", Custom).

**2c. Sale Contract (4.4.1).** The submittable doctype itself: customer(s)/joint owners, unit,
agreed price & breakdown, payment plan, schedule child table. On submit: unit →
`Agreement Signed` (via `services.unit_status.transition()`, never a direct field write),
Payment Schedule generated from the chosen Payment Plan Template, and a minimal `Revenue
Contract` stub record created (method/transaction price only — the actual IFRS 15 Revenue Run
engine is explicitly Phase 4 in the master table; this phase only creates the record Phase 4
will later compute against, per Section 3's "On submit → ... creates Revenue Contract").

**2d. Invoices & receipts (4.4.2-4.4.4).** The scheduled job that turns Payment Schedule lines
into Sales Invoices (date-based: X days before due; milestone-based lines wait for Construction
Milestone, which doesn't exist until Phase 5 — so only date-based lines fire this phase, and
milestone lines are left pending with that explicitly noted, not silently dropped). Invoices
credit a Contract Liability account, not revenue. Receipts via ERPNext's stock Payment Entry,
allocated oldest-first.

**2e. Reminders (4.4.5).** T-7/T-1/due/+7/+30 reminder records. This phase ships the scheduling
and an in-app/email reminder (Frappe's own `Notification` + a `Payment Reminder Log`); WhatsApp/
SMS need `WhatsApp Settings`/`SMS Settings` and real provider credentials this environment
doesn't have — stubbed as a pluggable send function with email as the only wired channel,
flagged as a risk below, not silently faked.

**2f. CRM sources & routing.** `Lead Source Mapping` only (which marketing channel a lead came
from, and which sales team/agent it routes to). The master prompt lists a full `crm` app
(Frappe CRM) as *optional, after verification* — not installing a second app sight-unseen this
phase; flagged for the owner to confirm before Phase 2g'/broker-portal work pulls it in.

**2g. 2D floor-plan viewer + Plan Mapper.** The guest-facing 2D/3D viewer already exists
(Phase 0's `/explore/<slug>`, `services/floorplan.py`/`structure.py`). What's missing is the
**admin side**: a tool to upload a floor plan image/SVG and draw/assign each unit's
`svg_element_id` polygon, instead of that field being hand-typed. Desk-side only this phase (no
new public page).

**2h. Payment gateways (LankaPay/PayHere).** Needs real merchant credentials this environment
doesn't have. Scaffolded as `Gateway Settings` + the `payments` app's controller interface,
without a real sandbox/production key — flagged for the owner, not built against guessed
endpoints.

This plan builds **2a now**. 2b-2h follow in the same order, each with its own commit and the
same tests/lint/migrate/demo/browser-check discipline as every phase so far.

## ERPNext reuse vs. new (2a)

| Need | Reuse | New |
|---|---|---|
| Versioned, approvable price lists | — (ERPNext's own `Price List`/`Item Price` are flat, no floor-rise/premium formula, no workflow approval built in) | `Unit Price List`, `Unit Price Rule` |
| A priced snapshot with validity/discount | — | `Unit Price Quote` |
| Discount-above-threshold approval | An explicit guarded state machine in `services/pricing.py` (`transition_quote()`), not Frappe's `Workflow` doctype — this app's own established pattern from Phase 1's `services/unit_status.transition()`, not a second, differently-shaped mechanism for the same kind of problem | — |
| Computing/aggregating a price | `services/pricing.py` (Phase 0's `product_unit_totals`/`project_unit_totals` MIN/MAX aggregates — unchanged, they already just read `list_price`) | `services/pricing.compute_price()` |

## Design decisions (2a)

- **One active `Unit Price List` per Project at a time** (effective-dated, `workflow_state`
  Draft → Pending Approval → Active → Superseded). Simpler than resolving overlapping lists;
  revisit only if a real need for parallel price books (e.g. a VIP list) shows up.
- **`Unit Price Rule` is a child table of `Unit Price List`**, one row per Project Product (not
  a separate top-level list) — a price list is naturally "this project's rates," not something
  reused across projects.
- **The formula is exactly Section 4.3's**: `base_rate × area + floor_rise × (floor −
  start_floor) + view/corner/parking premiums + other charges − approved discounts`. `area` is
  `area_super` (falling back to `area_carpet`) for apartments, `plot_extent_perches` for land —
  whichever the unit actually has. `start_floor` is a field on the rule (default 1), not derived
  from Building, since a tower's priced "first floor" and its structural ground floor aren't
  always the same thing.
- **`Property Unit.list_price` becomes read-only, computed by
  `services.pricing.compute_price()`** on: the unit's own save (if its project has an Active
  price list), the price list's workflow transition to Active, and a bulk "re-price this
  project" button with a before/after preview table (no silent mass-write). A unit with no
  Active price list for its project keeps falling back to whatever `list_price` already holds
  (demo/legacy data), so old projects don't break.
- **Discounts are themselves a `Unit Price Quote`**, not a bare "type a number" field. A quote
  snapshots every component, has a validity window, and a discount past a configurable threshold
  must go through the Workflow before the quote can be marked Approved. Section 2c (Sale
  Contract) will reference an Approved quote rather than re-deriving price.
- **No GL postings here.** Nothing in 2a touches accounts — it only computes and stores a
  number on `Property Unit`/`Unit Price Quote`. Revenue/invoicing is 2c-2d.

## New DocTypes (2a)

- **`Unit Price List`** (submittable-style via Workflow, not `is_submittable`): project,
  effective_from, effective_to, workflow_state, child table `rules` (`Unit Price Rule`).
- **`Unit Price Rule`** (child, options `Project Product`): base_rate (per sq ft or per perch,
  by the product's category), rate_basis (Select: Per Sq Ft / Per Perch), start_floor,
  floor_rise_amount, view_premiums (small table or a few named Currency fields — sea/lake/park/
  road/city — kept flat, not a second child table, since the list is fixed and short),
  corner_premium, parking_slot_rate, phase_escalation_percent, phase_escalation_after_percent_sold.
- **`Unit Price Quote`**: unit, price list used, every computed component (read-only snapshot),
  discount_amount, discount_reason, valid_till, workflow_state (Draft → Pending Approval →
  Approved/Rejected), linked customer/lead (optional at quote stage).

## Hooks

- No new `doc_events` entries. `Unit Price List` and `Unit Price Quote` state changes go
  through `services.pricing.transition_list()`/`transition_quote()` (whitelisted service
  functions, same shape as `services.unit_status.transition()`), which call
  `frappe.get_doc(...).save()` themselves after validating the transition -- not a doc event
  reacting after the fact.
- `Property Unit.validate()` gains one more step: recompute `list_price` from the project's
  Active price list, if one exists (falls through untouched otherwise). This lives in the
  doctype's own controller, matching how `building_label`/`floor_no` are already derived in
  `Property Unit.validate()` from `building`/`floor` -- not a separate hook.

## Risks / open questions for the owner

- The exact premium amounts (view/corner/parking) and escalation thresholds are illustrative
  placeholders in demo data, same caveat as Phase 1's Sri Lanka rates — a real pricing team sets
  the actual numbers before go-live.
- 2e's reminders are email-only this phase; WhatsApp/SMS need real provider credentials.
- 2f deliberately does not install the `crm` app; only `Lead Source Mapping`.
- 2h (gateways) needs real LankaPay/PayHere merchant credentials — scaffolded, not wired to a
  live sandbox.

## Test plan (2a)

- `compute_price()` matches the Section 4.3 formula component-by-component for a known rule/unit
  (base rate × area, floor rise, each premium, phase escalation, minus an approved discount).
- A unit with no Active price list for its project keeps its existing `list_price` untouched.
- Bulk re-price preview shows before/after without writing until confirmed.
- A discount above the configured threshold on `Unit Price Quote` cannot reach `Approved`
  without passing through the Workflow's approval step.
- `Unit Price List` recomputes every unit in its project exactly once when it becomes Active,
  and does nothing when any other doctype's list becomes Active.
