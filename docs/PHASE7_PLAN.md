# Phase 7 Plan — Procurement/Finance/Admin desk navigation, People (HRMS), Group Dashboard

Source: the business sent a full ERP module-map mockup (`Reality Flow — full ERP module
map.pdf`, Dec 2026) showing the intended left-nav for the whole product and a "Group
Dashboard" home screen. Cross-checking it against `docs/BUILD_PROMPT.md` section 2 ("map,
don't rebuild") and section 11 ("Phases"): almost every item in that nav already exists —
SALES & CRM, PROPERTY CATALOGUE, CONSTRUCTION, Revenue Recognition and Sri Lanka Tax & FX
under FINANCE, and both PORTALS items all shipped in Phases 0–6. What's actually new:

1. Procurement, the rest of Finance & Accounts, and Reports & Admin are **desk navigation
   only** — ERPNext/Frappe already ship Supplier, Purchase Order, Request for Quotation,
   General Ledger/Accounts Payable/Accounts Receivable reports, Bank Account/Bank
   Reconciliation Tool, User, Role and Activity Log. Section 2's own table says so
   ("Procurement & stores | ... Purchase Order ... | Link to cost codes & BOQ lines" —
   already done in 6a via `Progress Claim.contractor` → Supplier). Nothing here needs a new
   DocType; it needs workspaces so these aren't invisible in the Reality Flow desk.
2. **People** was scoped as HRMS from the start (BUILD_PROMPT's own Phase 0 line: "ERPNext
   v16 + HRMS + `prime_estate` app scaffold") but the `hrms` app was never actually
   installed — a real gap, not a deferred nice-to-have. Attendance and Leave Application
   don't exist anywhere in this site without it.
3. **Group Dashboard** is a genuinely new desk Page — nothing today aggregates *across*
   projects the way Project Dashboard (Phase 4c) does for one project at a time.

Out of scope for this phase, confirmed by what the mockup itself does *not* show and by
`docs/BUILD_PROMPT.md`'s own later-numbered roadmap items: Creative Hub (3b/3c), the
"Differentiators" waves (6b/6c), land & legal, handover & snags, condominium management,
broker portal, payroll run/EPF-ETF-APIT reports, and AI & polish (phase 7 in
BUILD_PROMPT's own numbering — OCR, risk scoring, WhatsApp assistant). None of those are
in the module map, so none of them are built here. Three sub-stages, same discipline as
every prior phase, each shippable on its own:

## 7a. Procurement, Finance & Accounts, and Reports & Admin desk navigation

No new DocTypes or service functions — this is Workspace fixtures (`fixtures/workspace.json`
already holds every existing workspace) plus small configuration:

- **Procurement workspace**: shortcuts to Supplier, Purchase Order, Request for Quotation,
  Supplier Quotation. A `Supplier Group` fixture record "Contractor" alongside ERPNext's
  stock "All Supplier Groups" so Progress Claim's existing `contractor` (Link Supplier)
  field has a real grouping to filter/report on, separate from material suppliers like
  ready-mix concrete.
- **Finance & Accounts workspace**: shortcuts to the General Ledger, Accounts Payable,
  Accounts Receivable reports, Bank Account, Bank Reconciliation Tool, plus the three
  existing Revenue Query Reports (Revenue Waterfall, Contract Asset vs Liability, Revenue
  Reconciliation) and the Sri Lanka module links, so Finance has one place that covers both
  what Phase 5 built and ERPNext's native GL/AP/AR/bank tools.
- **Reports & Admin workspace**: shortcuts to every Query Report built so far (Commitment
  Register, Commission Ledger, Sales Target vs Actual, plus the three Revenue reports) under
  one roof, and to User, Role, Activity Log — a System Manager's actual home base.
- Demo data: a couple of realistic Purchase Orders against the existing "Ceylon
  Construction (Pvt) Ltd" contractor and a new material supplier ("Lanka Readymix Ltd",
  matching the mockup's own example), tagged to the Contractor/Material Supplier groups.
- No new tests (no new logic) — verified by migrate + a live browser-check that all three
  workspaces render with working links, same bar as Phase 4c's dashboard page.

## 7b. People (install `hrms`, wire a People workspace)

- `bench get-app hrms` + `bench --site prime-estate.local install-app hrms` — closes the
  Phase-0 gap, not a new dependency decision (BUILD_PROMPT called for it from day one, and
  it's a first-party Frappe app, not a 3rd-party SDK of the kind the "never add a
  dependency" rule is actually about).
- **People workspace**: shortcuts to Employee (staff directory), Attendance, Leave
  Application, Branch, Department.
- Demo data: a Branch per existing demo project's city, a handful of Employee records
  (sales executives already referenced by email in Phase 6c's demo data get a matching
  Employee record so "Staff Directory" isn't empty next to Sales Targets), a few Attendance
  marks and one Leave Application.
- No prime_estate service code needed — HRMS's own doctypes do the work. Still runs the
  full discipline minus "tests" (no new Python to test): migrate, demo, browser-check,
  commit, push.

## 7c. Group Dashboard

A new desk Page (`project_catalogue/page/group_dashboard`), matching the mockup: KPI cards
(Units Sold ratio, Revenue Recognised YTD, Construction Spend vs Budget, Commission Payable
Outstanding), a Revenue vs Construction-spend-by-month chart across every project (not
scoped to one Building the way Phase 4c's page is), a Sales Targets panel (reusing
`services/sales_kpis.py` per Sales Executive for the current period), and a Recent Activity
feed spanning Sale Contract, Commission Entry, Progress Claim, Retention Release, Revenue
Run and Purchase Order.

- `services/group_dashboard.py`: pure read-only aggregation functions, one per card/panel,
  each independently testable (`units_sold_summary()`, `revenue_recognised_ytd()`,
  `construction_spend_vs_budget()`, `commission_payable_outstanding()`,
  `revenue_vs_construction_by_month()`, `recent_activity(limit=10)`) — reusing
  `services/revenue.py`, `services/construction.py`, `services/sales_kpis.py` rather than
  re-deriving any of that math.
- `group_dashboard.js`: same `frappe.ui.Page` discipline as `project_dashboard.js` (Phase
  4c's gotcha, documented above) — a dedicated child div appended to `page.body` once, never
  re-`.html()`ing `page.body` itself.
- `tests/test_group_dashboard.py`: what would actually break — an aggregation across zero
  projects/contracts returns zeros/empty, not a crash; a cancelled contract/voided
  commission is excluded; the by-month chart buckets correctly across a year boundary.
- Full discipline: code → demo data (nothing new needed if 7a/7b and Phases 0–6's demo data
  already cover it — verify, only add if a card would otherwise render empty) → tests →
  lint → migrate → `bench execute prime_estate.demo.setup` → run tests → browser-check →
  commit → push.
