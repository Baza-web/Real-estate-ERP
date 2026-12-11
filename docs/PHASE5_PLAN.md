# Phase 5 Plan — Revenue Run (IFRS 15 / SLFRS 15)

`Revenue Contract` has existed since Phase 2c as a stub (transaction price + method
classification only, created automatically by `services.sale_contract.on_submit()`) with
an explicit note in its own field description that "the actual revenue recognition
computation is a later phase." This is that phase: `docs/BUILD_PROMPT.md` section 4.6.

## Why this doesn't have to wait for the Construction module

Section 4.6's formula needs "cost incurred to date... from GL with Project/Building
dimensions." Section 4.7 (Construction cost control: BOQ, Progress Claims, Commitment
Register) is how that cost would *normally* get into the GL in production, and it isn't
built yet. But Revenue Run's job is to **read** GL data, not to post the construction
spend itself — any `Journal Entry`/`Purchase Invoice` tagged with the `Building` Accounting
Dimension (registered back in Phase 1) already produces exactly the GL shape this phase
needs, however those entries get there. So this phase can ship now, reading whatever
construction-cost entries exist (hand-posted via a plain Journal Entry today), and Phase
6 (Construction module) will simply mean those entries start arriving automatically from
Progress Claims instead of by hand — no rework here.

**Approximation, stated explicitly** (same discipline as `sunlight.py`/`floorplan.py`):
"excluding land & uninstalled materials" is implemented as a new `Account.is_construction_cost`
checkbox finance sets once per account, rather than real inventory/BOQ tracking of what
has actually been built into the structure. An account for land or warehoused-but-unused
materials is simply never flagged, so it's excluded by construction, not by inference.
Correct once Phase 6 exists (POs/stock only move to a flagged WIP account on actual use);
approximate but honest until then.

Six pieces, each shippable on its own (tests/lint/migrate/demo/browser-check), same
discipline as every prior phase. New module: **Revenue** (`prime_estate/revenue/`).

## 5a. `Project Cost Estimate`

Total estimated construction cost per `Building`, dated/revisable — same `effective_from`
+ `_latest()`-as-of-date lookup shape as `services/sri_lanka/rates.py`, not a single
mutable total (a revised budget keeps the old one on record).
- Fields: `building` (Link, reqd), `effective_from` (Date, reqd), `total_estimated_cost`
  (Currency), `notes` (Small Text, e.g. "revised after Q3 steel price increase").
- `services/revenue.py: get_cost_estimate(building, as_of=None)` — the `_latest()` lookup.

## 5b. Cost-to-date from the GL

- Custom Field `Account.is_construction_cost` (Check) — finance flags the real WIP/
  labour/subcontract accounts; land and material-stock accounts are left unflagged.
- `services/revenue.py: cost_incurred_to_date(building, as_of=None)` — sums GL Entry
  `debit - credit` for `is_construction_cost` accounts carrying that Building's Accounting
  Dimension value, `posting_date <= as_of`.
- `services/revenue.py: percent_complete(building, as_of=None)` — cost ÷ 5a's estimate,
  clamped to [0, 1]; returns `None` (never a guessed number) if there's no cost estimate
  yet for that building as of that date.

## 5c. Revenue Contract: the missing spec fields

`docs/BUILD_PROMPT.md`'s Revenue Contract line promises fields the Phase 2c stub never
had room for: `legal_basis_note`, `significant_financing_flag`, `significant_financing_rate`,
`capitalised_commission`. Plus the running totals Revenue Run needs to post *differences*
rather than restating full balances each month: `building` (fetched from `unit.building`),
`percent_complete`, `cumulative_revenue_recognized`, `cumulative_cost_of_sales_recognized`,
`estimated_unit_cost` (this unit's share of 5a's building total, allocated by the unit's
`agreed_price` as a proportion of all sold units' `agreed_price` in that building — a
relative-value allocation, not a floor-area one, since transaction price already reflects
each unit's relative worth; stated explicitly as a simplification in the module docstring).

- `services/sale_contract.py: on_submit()` gains a `significant_financing_flag` auto-check
  (not a full effective-interest-rate computation, which is explicitly out of scope for
  this sub-stage and left for whoever does the actual discounting math): compare the
  schedule's last due date to the unit's Development Project `expected_completion`; flag
  when they differ by more than 365 days. Still a plain field a Sales Manager can override
  — the flag only *surfaces* a case for legal/finance review, same as the method field
  already does.

## 5d. The `Revenue Run` doctype + engine

Submittable, one per `Building` per `period_end_date` (spec: "per building/phase").
- Child table `Revenue Run Line`: `revenue_contract`, `unit` (fetched), `method` (fetched),
  `transaction_price`, `estimated_unit_cost`, `invoiced_to_date` (sum of this contract's
  schedule rows with a `sales_invoice` set), `opening_cumulative_revenue`,
  `revenue_this_period`, `closing_cumulative_revenue`, `opening_cumulative_cost_of_sales`,
  `cost_of_sales_this_period`, `closing_cumulative_cost_of_sales`,
  `contract_asset_liability_balance` (`invoiced_to_date - closing_cumulative_revenue`;
  positive = remaining Contract Liability, negative = a Contract Asset).
- `services/revenue_run.py: generate(building, period_end_date)` — builds a **draft**
  Revenue Run from every non-Cancelled Revenue Contract whose unit is in that building:
  - `Over Time`: `revenue_this_period = percent_complete × transaction_price −
    opening_cumulative_revenue` (5b's `percent_complete`); same shape for cost of sales
    against `estimated_unit_cost`.
  - `Point in Time`: nothing recognised until the unit's status reaches `Handed Over`;
    the run covering the period that transition happened in recognises the full
    remaining balance in one line, every other run recognises nothing for that contract.
  - Never recomputes a contract that's already fully recognised (`closing == transaction_price`)
    — a re-run for the same or a later period is a safe no-op for it, not a double-post.
- On submit: for each line, Debit Contract Liability up to its *pre-this-run* balance and
  any excess to Contract Asset, Credit Revenue, for `revenue_this_period`; Debit Cost of
  Sales, Credit Construction WIP for `cost_of_sales_this_period` — one Journal Entry per
  leg, each line carrying the Property Unit Accounting Dimension, exactly as section 4.6
  asks for ("creates Journal Entries with Property Unit dimension"). Writes the two JE
  links back onto the Revenue Run and pushes each line's closing balances onto its Revenue
  Contract (`cumulative_revenue_recognized`, `cumulative_cost_of_sales_recognized`,
  `percent_complete`) so the next run's opening balances are correct.
- New `Company` custom fields (same lazy get-or-create pattern as
  `_get_or_create_contract_liability_account`): `revenue_account`, `cost_of_sales_account`,
  `construction_wip_account`, `contract_asset_account`.
- On cancel: reverses (not deletes) — a cancelling Journal Entry for both legs, and rolls
  back each line's contract back to its opening balances. Historical Revenue Runs are
  never edited in place.

## 5e. Reports

Three Frappe Query Reports reading straight off Revenue Contract/Revenue Run — no new
computation, just the views section 4.6 asks for:
- **Revenue Waterfall** — revenue recognised by building by month.
- **Contract Asset / Liability** — current balance per contract, signed (asset vs
  liability) and grouped by building.
- **Revenue Reconciliation** — per contract: invoiced to date, collected to date (from
  Payment Entry allocations, reusing what `services/invoicing.py` already tracks),
  revenue recognised to date, and the three deltas side by side.

## 5f. Demo data + tests + lint/migrate/run-tests/browser-check + commit/push

Demo: a Project Cost Estimate + a handful of hand-posted Journal Entries tagged with
YOLO Residencies' Tower A Building dimension (simulating pre-Phase-6 manual cost entry),
enough `Over Time` and `Point in Time` sold units with a mix of invoiced/not-yet-invoiced
schedule rows to exercise both the Contract Asset and Contract Liability branches, then
one generated-and-submitted demo Revenue Run.

## Test plan

- 5a: revision picks the latest `effective_from` on/before the given date, never a future
  one; no estimate yet for a building returns `None`.
- 5b: cost sums only `is_construction_cost` accounts, only that building's dimension,
  only entries on/before `as_of`; no estimate yet → `percent_complete` is `None`, not 0.
- 5c: the financing flag fires only when the gap exceeds 365 days; `estimated_unit_cost`
  allocation sums back to the building's total estimated cost across its sold units.
- 5d: `Over Time` revenue/cost-of-sales exactly matches hand-computed `% × amount −
  opening`; `Point in Time` recognises nothing before handover and the full balance in the
  handover-period run; a contract already fully recognised is untouched by a later run
  (no double-posting); the JE split between Contract Asset and Contract Liability matches
  `invoiced_to_date` by hand; cancelling a submitted run reverses both JEs and the
  contracts' cumulative balances.
- 5e: each report's numbers match hand-computed totals from the same demo data.
