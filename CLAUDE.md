# Working in this repo (Reality Flow / `prime_estate`)

This file is what a fresh Claude Code session should read first — it's the project's
memory: house style, discipline, and where things stand, so every session builds the same
way instead of re-deriving conventions from scratch. For *what the product is* and *what's
shipped*, read `README.md` and `docs/BUILD_PROMPT.md` (the full spec) first; for the
detailed scope of each phase, read `docs/PHASE{0,1,2,3,4}_PLAN.md`.

## House style (non-negotiable, established since Phase 0)

- **Service functions own every state change.** A DocType's own `.py` controller stays
  thin; the actual logic lives in `prime_estate/services/<name>.py`, called from the
  controller or a whitelisted endpoint. Nothing outside a service function ever writes a
  status/money field directly (e.g. `Property Unit.status` only changes via
  `services.unit_status.transition()`/`advance_to()`/`release_to_available()` — never
  `doc.status = "X"; doc.save()` from anywhere else).
- **Dated config is read through a lookup, never hardcoded.** `services/sri_lanka/rates.py`
  pattern: a doctype with `effective_from`, a `_latest()` helper picks the active record
  as-of a date. Applies to tax rates, FX rates, payroll settings, foreign-ownership rules.
- **Guest-data boundary.** Anything serving unauthenticated/public traffic (the Explorer's
  `services/explorer.py:public_unit()`, the public website) must build a curated dict by
  hand — never serialize a full doc. Non-Available units never leak price/holder/cost data
  to a guest. The buyer portal (`services/portal.py`) has the same rule but for *a buyer's
  own* data only, never another buyer's.
- **Frappe's own permission engine does the access-control work.** Link fields to
  Development Project are left with default `ignore_user_permissions` (unset) specifically
  so a `User Permission` grant on one project auto-filters every linked doctype (units,
  contracts, visits, gallery) for that user — don't write manual filtering code where this
  mechanism already applies. See `services/sales_access.py` (Phase 4a).
- **Every phase gets a doc, every sub-stage ships independently.** Before building, write
  `docs/PHASEN_PLAN.md` scoping ordered sub-stages. Each sub-stage is shippable on its own:
  code → demo data → tests → lint → migrate → `bench execute prime_estate.demo.setup` →
  run tests → browser-check in an actual page load → commit → push. Don't batch several
  sub-stages into one untested commit.
- **Never add a dependency for something a small, well-tested service function can do.**
  Phase 3g (sunlight) and Phase 4b (FX) both chose a pure-Python/plain-HTTP approach over
  pulling in a 3D/finance SDK. Reference external projects (House3D, building-sunlight-
  simulator) for *design ideas only* when their license/runtime makes them unsuitable as an
  actual dependency — say so explicitly in the module docstring, same as `floorplan.py` and
  `sunlight.py` already do.
- **Test what would actually break.** A unit with a field unset returns `None`/no block,
  never a guessed default (see `test_sunlight.py`). Concurrency-sensitive logic (holds) gets
  an actual concurrent test, not just a happy-path one.

## Custom desk Page gotcha (`frappe.ui.Page`, this Frappe build)

`page.body` and `page.main` are **the same element**, and `page.add_field()`'s toolbar
fields (`page.page_form`) are `prependTo(page.main)` once at construction -- so a page
controller that re-renders with `$(page.body).html(...)` on every refresh silently wipes
its own project/currency picker fields after the first render (they go undetached-but-not-
in-DOM; no error, the fields just vanish). Hit and fixed building `project_dashboard.js`
(Phase 4c): mount a dedicated child div (`this.$content = $('<div>').appendTo(page.body)`
once in the constructor) and only ever `.html()` *that*, never `page.body` directly. This
build's header/toolbar also uses a redesigned `es-button`/`es-segmented-button` markup, not
stock Frappe's Bootstrap toolbar -- don't assume `.page-form`/`.btn` selectors from older
Frappe docs or training data match what's actually in the DOM; inspect the live page first.

## Recovering the local dev environment after a container restart

This sandbox's bench/MariaDB/Redis do not survive a worker restart. To get back to a
working `prime-estate.local:8000`:

```bash
grep -q "prime-estate.local" /etc/hosts || echo "127.0.0.1 prime-estate.local" >> /etc/hosts
redis-cli -p 13000 ping 2>/dev/null || redis-server --port 13000 --daemonize yes
redis-cli -p 11000 ping 2>/dev/null || redis-server --port 11000 --daemonize yes
service mariadb start   # "ERROR 1045 (28000)" in its own status check is harmless noise
mkdir -p /home/frappe/tmp_logs && chown frappe:frappe /home/frappe/tmp_logs
su - frappe -c "cd /home/frappe/frappe-bench && setsid nohup bench serve --port 8000 \
  > /home/frappe/tmp_logs/bench_serve.log 2>&1 < /dev/null &"
```
Then poll `curl -s -o /dev/null -w "%{http_code}\n" http://prime-estate.local:8000/` — the
first check can race the server starting; don't assume failure from one 000/connection-
refused without a short retry. Default login for screenshots:
`bench --site prime-estate.local set-admin-password <pw>`, then POST
`/api/method/login` with `usr=Administrator`. `bench build --app prime_estate` (after
editing a raw `public/js/*.bundle.js`) needs Node ≥24 on PATH (`/opt/node24/bin`, not the
default `/opt/node22`) and `yarn` (`npm install -g yarn` if missing).

**Outbound HTTP from bench/Python after a restart** (needed by anything that calls a live
API, e.g. `services/fx.py`): `/etc/environment`'s `HTTPS_PROXY`/`https_proxy` bake in the
agent-proxy's port from *this* container's first boot, but `su - frappe` (a login shell)
re-applies that stale port from `/etc/environment` via PAM even if you pass a fresh
`HTTPS_PROXY=...` on the same command line — and `requests`/urllib prefer the *lowercase*
`https_proxy`, so overriding only the uppercase one still silently uses the stale port.
Always override **both cases** together, and do it for every `su - frappe` invocation that
makes an outbound call (console, `bench execute`, and the `bench serve` process itself —
restart it too after a container restart, not just redis/mariadb):
```bash
REAL_PROXY=$(grep -o 'http://127.0.0.1:[0-9]*' <<< "$HTTPS_PROXY")  # this shell's own (correct) port
su - frappe -c "HTTPS_PROXY=$REAL_PROXY https_proxy=$REAL_PROXY bash -c 'cd /home/frappe/frappe-bench && setsid nohup bench serve --port 8000 > /home/frappe/tmp_logs/bench_serve.log 2>&1 < /dev/null &'"
```
A `ProxyError`/`Connection refused` on port `44289` (or any port that doesn't match this
root shell's own `$HTTPS_PROXY`) from inside a `bench execute`/console call is this, not a
real network-allowlist problem.

**`bench console < script.py` is an IPython REPL fed via stdin** — a `for`/`if` block needs
an explicit trailing blank line after its indented body or IPython hangs on a `...:`
continuation prompt and silently drops/reorders later statements, including inside nested
loops. For anything beyond a one-liner, prefer `bench execute <dotted.path.to.a.function>`
against a real `def run():` written into a throwaway module under the app's own package
(`apps/prime_estate/prime_estate/_tmp_x.py`, deleted afterwards) — it has no blank-line
footgun and its stdout isn't line-wrapped/truncated the way a long console session's is.

**Cancelling/deleting a Sale Contract does not touch its Unit Booking.** `sale_contract.
on_cancel()` calls `unit_status.release_to_available()` on the *unit* but leaves the
originating `Unit Booking` doc sitting there, still `status: "Booked"`. If that unit is
later reused by `_ensure_unit_booking()` (demo data, a retried script, …), its per-unit dedup
(`filters={"unit": unit, "status": ["!=", "Cancelled"]}`) finds that stale booking and hands
back *its* customer — silently, regardless of which customer the caller actually asked for.
Cleaning up demo/test data that created Sale Contracts must explicitly delete every `Unit
Booking` for the customers involved too, not just the contracts.

## Current state (keep this section current — update it at the end of each phase)

- **Phases 0–3g shipped**: catalogue, gallery, pricing, sales pipeline (bookings → contracts
  → invoicing → reminders), lead routing, Sri Lanka compliance module, buyer portal, 3D/2D
  Unit Explorer with sunlight-exposure estimate. 38 DocTypes, 108+ tests, all green.
- **Phase 4 shipped**: per-project Sales Executive access (`services/sales_access.py`, a
  "Manage Sales Access" button on Development Project, a dedicated Role backed by Frappe's
  own `User Permission` mechanism — no manual filtering code); live FX rates
  (`services/fx.py`, `open.er-api.com` — *not* Frankfurter, which doesn't publish LKR at
  all, and *not* literally scraped from Google; see `docs/PHASE4_PLAN.md` for why — with a
  daily scheduler refresh and a "Refresh Rates Now" button on FX Rate Source); a Project
  Dashboard desk page (`project_catalogue/page/project_dashboard`) showing per-project
  available/in-progress/sold unit counts and values with a currency switcher, click-through
  to a pre-filtered Property Unit list; and a desk-only "Walkthrough & Photos" dashboard
  block on the Property Unit form (`services/unit_media.py` +
  `public/js/property_unit.js`) surfacing the unit's `Gallery Item` records with
  `media_type: Video`/`status: Approved for Use` as an embedded player (YouTube iframe,
  direct `<video>` for an mp4/webm/ogg URL, or a plain link as a last resort), plus its
  approved photos — shows nothing when a unit has no approved media, never a broken embed.
  137 tests, all green.
- **Phase 5 shipped**: IFRS 15/SLFRS 15 revenue recognition. `Project Cost Estimate`
  (dated-lookup doctype, one per Building) backs `services/revenue.cost_incurred_to_date()`,
  which sums every `is_construction_cost`-flagged GL account's non-cancelled debits for a
  building as of a date. `Revenue Contract` gained `revenue_recognition_method` ("Over Time"
  / "Point in Time"), `legal_basis_note`, `status`. `services/revenue_run.py` computes,
  per Building per run, each contract's revenue-this-period (Over Time: percent-complete ×
  transaction price; Point in Time: full balance at handover, nothing before) and splits the
  post-submit journal entry into Contract Asset/Contract Liability based on `invoiced_to_date`
  vs. `cumulative_revenue_recognized` — a `Revenue Run` doctype drives it with a desk button,
  idempotent per building/period. Three Query Reports under the `Revenue` workspace:
  *Revenue Waterfall* (revenue/cost-of-sales/gross-profit by building/month), *Contract
  Asset vs Liability* (per-contract balance + classification), *Revenue Reconciliation*
  (ties a run's postings back to its GL Journal Entry). 164 tests, all green.
- **Phase 6 shipped**: 6a construction cost control — `Cost Code`, `Bill of Quantities` +
  `BOQ Item`, `Variation Order`, `Progress Claim`, `Retention Release`, and a `Commitment
  Register` report, replacing Phase 5's single hand-posted cost Journal Entry stand-in. 6b
  commissions — `Commission Entry` (one per Sale Contract with a Channel Partner booking),
  `services/commission.py` driving a Pending → Approved → Paid status machine the same way
  `services/unit_status.py` does (only the service's `approve()`/`mark_paid()`/
  `void_for_contract()` may move status, via `doc.db_set(...)`; `validate()` throws on any
  other status change), `mark_paid()` posting an explicit Journal Entry; a Commission Ledger
  report; auto-voided (not deleted) when its Sale Contract cancels, unless already Paid. 6c
  Sales KPIs — `Sales Target` (plain per-period record, not a `_latest()`-lookup doctype;
  `sales_executive` + `period` "YYYY-MM" + optional `development_project`), attributed via
  Sale Contract's own standard `owner` field rather than a new duplicating field;
  `services/sales_kpis.py:actual_for_period()`; a "Sales Target vs Actual" Query Report
  (deliberately not a custom desk Page, per the `frappe.ui.Page` gotcha above). 6d unit QR
  codes — `services/unit_qr.py:generate_unit_qr()` (pyqrcode, already a transitive Frappe
  dependency — no new dependency added) writes an SVG to Property Unit's own native
  `qr_code` field (Attach Image) encoding that unit's public Explorer URL (plus `&contract=`
  once it has a submitted Sale Contract); a guest-safe `get_contract_status(contract)`
  look-up (`allow_guest=True`, looks up by Sale Contract name as an unguessable token,
  returns `None` rather than throwing for a nonexistent/cancelled contract) is built,
  whitelisted and tested but **not yet wired into the Explorer front-end**
  (`public/js/explorer.bundle.js` doesn't read `?unit=`/`?contract=` yet — see "still open"
  below); a "Generate QR Code" button on the Property Unit form. 204 tests, all green.
- **Known Frappe gotcha hit this phase**: an unset Link field (e.g. Sales Target's
  `development_project`) is stored as SQL `NULL` in this build, not `""` — a filter must
  match `field_value or ["in", ["", None]]`, never assume one convention. Bit both
  `services/sales_kpis.py` and `demo.py`'s idempotency check; fixed in both.
- **Phase 7 shipped**: 7a desk navigation for three previously-implicit areas —
  `Procurement` (Supplier/Purchase Order/Purchase Receipt, a `Supplier Group` fixture),
  `Finance & Accounts`, and `Reports & Admin` workspaces, each with its own dedicated
  `module.txt` module so it gets its own top-level app-sidebar silo instead of nesting
  under an existing one (a Workspace's `module` field controls its URL nesting:
  `/desk/<module-slug>/<workspace-name-slug>`). 7b installs the `hrms` app and adds a
  `People` workspace (Employee/Attendance/Leave Application/Branch/Department); hrms
  resolves a Leave Application's holiday calendar through a submitted `Holiday List
  Assignment` doctype, not a plain field (`hrms/utils/holiday_list.py`), so
  `demo.py:_ensure_holiday_list_assignment()` creates a `Holiday List` + a company-level
  `Holiday List Assignment` before any demo Leave Application is submitted — without it,
  submission throws `ValidationError: No Holiday List was found`. 7c Group Dashboard —
  `services/group_dashboard.py`, the group-wide (all-projects) counterpart to Phase 4c's
  per-project Project Dashboard: units sold, revenue recognised YTD, construction spend vs.
  budget, commission payable outstanding, a revenue-vs-construction-spend bar chart, a Sales
  Targets panel, and a Recent Activity feed — every aggregate reads through the doctypes
  that already own that data (Revenue Run/Revenue Run Line, `services.revenue`,
  `services.construction`, `services.commission`, `services.sales_kpis`), never
  re-deriving the math. Restricted at the `Page.roles` level (Sales Manager/Accounts
  Manager/System Manager only, explicitly excluding the scoped "Sales Executive" role)
  because its aggregation reads across every project via `frappe.get_all()`, which does
  **not** enforce Frappe's per-project User Permission filtering the way `frappe.get_list()`
  does — a Sales Executive must never reach this page, since doing so would bypass the
  Phase 4a project-scoping relied on everywhere else. 213 tests, all green.
- **Frappe gotcha hit this phase — Workspace/Page routing, and fixture deletes don't
  delete**: a Workspace whose name slugifies to the same route as a custom `frappe.pages[...]`
  Page (both → e.g. `group-dashboard`) shadows the Page — visiting that URL always resolves
  to the Workspace (just its header + shortcut tiles), and the real Page becomes
  unreachable. Fix: never give a dashboard Page its own same-named standalone Workspace;
  instead add it as a `"type": "Page"` shortcut inside an *existing* workspace (here, the
  root "Reality Flow" workspace's own `content`/`shortcuts`), and it resolves at
  `/desk/<the Page's own module-slug>/<page-name>` (e.g.
  `/desk/project-catalogue/group-dashboard`), matching how Phase 4c's Project Dashboard
  already resolves (`/desk/project-catalogue/project-dashboard`) — a bare `/desk/<page-name>`
  is *not* the stable URL for a custom Page in this build. Separately: **removing an entry
  from `fixtures/workspace.json` (or a module from `modules.txt`) does not delete the
  already-synced Workspace/Module Def document from the site** — `bench migrate` only
  upserts fixture rows, it never deletes a row dropped from the file. An abandoned
  Workspace/Module Def keeps existing (and keeps shadowing routes) until explicitly deleted
  with `frappe.delete_doc(..., force=True)`. Hit building Group Dashboard: a first attempt
  gave it a dedicated "Group Dashboard" Workspace + Module Def, which was then reverted in
  the fixture file, but the orphaned Workspace/Module Def docs kept silently shadowing the
  real Page until deleted directly from the DB.
- **Phase 8 shipped**: 8a Explorer QR deep-link wiring — `explorer.bundle.js` now reads
  `?unit=`/`?contract=` off the URL on load and auto-opens the matching unit panel (calling
  `get_unit()`/`get_contract_status()`), so a Phase 6d-generated QR code lands straight on its
  own unit with the contract status shown, not the bare Explorer. 8b Contract Cancellation —
  `Contract Cancellation` doctype (submitting it *is* the approval step, same pattern as every
  other approval-shaped flow in this app) + `services/cancellation.py` computing the
  forfeiture/refundable split (a dated, per-cancellation-overridable
  `default_forfeiture_percentage` on Company), posting a Contract Liability clear-down Journal
  Entry (forfeited amount to a new `forfeited_income_account`, the remainder as a cash/bank
  refund) and reversing any already-recognised revenue, then releasing the unit back to
  Available. 8c Unit Transfer — `Unit Transfer` doctype (also submit-is-approve) +
  `services/unit_transfer.py` moving a Sale Contract to a different unit: releases the old
  unit, advances the new one to "Agreement Signed", carries every already-invoiced Payment
  Schedule row forward untouched, regenerates only the unpaid tail against an optional new
  Agreed Price (via a scratch, never-inserted Sale Contract reusing
  `sale_contract.generate_schedule()`'s own arithmetic), and lets the linked Revenue Contract's
  `unit`/`building` re-fetch themselves through Frappe's own `fetch_from` machinery on save.
  231 tests, all green.
- **Frappe gotcha hit this phase — cancelling a doc with submitted backlinks**: cancelling a
  Sale Contract that has a submitted Contract Cancellation (or a submitted Sales Invoice)
  pointing at it throws `LinkExistsError` unless the doc being cancelled itself sets
  `self.ignore_linked_doctypes = [...]` inside a `before_cancel()` hook — this is a
  **document-level attribute read by `get_linked_docs()`/`check_if_doc_is_linked()`**
  (`frappe/model/delete_doc.py`), not a Custom Field property (there is no such thing as
  `ignore_cancel_restriction`, despite how plausible that name sounds — confirmed by `grep`
  turning up nothing). Fixed with `sale_contract.before_cancel()` on the `SaleContract`
  controller itself (not a one-off patch inside `cancellation.py`'s caller code), since *any*
  path that cancels a Sale Contract hits the same two backlinks; precedent for the pattern is
  ERPNext's own `sales_invoice.py`/`payment_entry.py`/`journal_entry.py`, which all set the
  same attribute from their own cancel-adjacent hooks. Separately: a Journal Entry row's
  `party_type`/`party` can only be set on a Receivable/Payable account — setting it on a
  Bank/Cash row throws `"Party Type and Party can only be set for Receivable / Payable
  account"` (hit building the cancellation refund leg, which doesn't need party tracking since
  it's a plain cash credit, not an invoice reconciliation).
- **Phase 9 shipped**: the user-requested UI/UX pass across all four surfaces, per
  `docs/PHASE9_PLAN.md`. 9a public website — lead-capture form, filters, shared
  `templates/includes/{nav,footer}.html` partials, mobile fixes. 9b 3D/2D Unit Explorer —
  floor/unit picker, enquiry CTA, a status-color legend, mobile fixes. 9c buyer portal —
  mobile-friendly payment schedule (scroll-fade + "swipe to see more" hint on
  `.pe-table-wrap`), a support contact line (`services/portal._support_contact()`, sourced
  from Company's own standard `phone_no`/`email` fields, not a new Custom Field), a per-row
  `overdue` flag on the payment schedule (past-due + still-unpaid), the unit's approved hero
  photo on `/my-units` cards (`services/portal._unit_hero_photo()`, same curated-query
  discipline as `services.unit_media.get_unit_media()` but a direct query since a Website
  User buyer has no desk permission to reach that whitelisted endpoint), and a breadcrumb +
  restyled summary on `/orders/<name>`. 9d desk — Contract Cancellation/Unit Transfer
  shortcuts added to the Sales Pipeline workspace (previously reachable only via a Sale
  Contract form button or manual search) grouped into labeled Pipeline/Post-Sale/Reports
  sub-sections; Cancel Contract/Transfer Unit get a distinct outline style + a
  `frappe.confirm()` step (previously identical styling and no confirmation as
  Grant Portal Access/Record Payment on the same form); a success toast on Generate QR Code;
  the Property Unit media grid's inline `style=` attributes factored into a shared
  `public/css/desk.css` (wired via `app_include_css`, previously unset); a basic tablet-width
  breakpoint on the Project/Group Dashboard stat-card and chart/panel layout. 245 tests,
  all green.
- **Bugs found and fixed along the way this phase (not the stated 9c/9d scope, but real,
  pre-existing, and surfaced by it)**: (1) `demo.py`'s buyer-portal demo Sales Order computed
  each payment-schedule row's `invoice_portion` independently as
  `round(amount / total * 100, 2)` — when three equal instalments rounded to the same
  percentage, the three-way split overshot 100% by a cent-scale fraction that, multiplied
  back by a multi-million-rupee `grand_total`, blew past ERPNext's own
  `validate_payment_schedule_amount()` 0.1 tolerance (ERPNext's `update_payment_schedule()`
  always overwrites a row's stored `payment_amount` from `grand_total * invoice_portion / 100`
  once `invoice_portion` is set, regardless of what the caller passed in). This had never
  manifested before because `unit.list_price` had, by coincidence, always landed on
  evenly-divisible values — it surfaced only once the demo order had to be freshly recreated.
  Fixed by making the last row's portion the exact remainder to 100.00, mirroring how its
  *amount* was already computed as the exact remainder, not an independently-rounded share.
  (2) `hooks.py`'s Custom Field fixture filter was missing four Phase 5 revenue/cost-of-sales/
  construction-WIP/contract-asset account fields *and* the two Phase 8b cancellation fields
  (`default_forfeiture_percentage`, `forfeited_income_account`) — running `export-fixtures`
  for 9d's workspace change would have silently dropped the latter two from what a fresh site
  install gets (the checked-in `custom_field.json` still had them from some earlier export,
  but the current filter no longer named them). All six are now in the filter.
- **Frappe gotcha hit this phase — a desk Page's own CSS is served live without a build step,
  but a `.col-sm-*` grid override needs `flex`, not just `width`**: unlike esbuild-bundled
  assets (`explorer.bundle.js`), a custom `frappe.ui.Page`'s own
  `page/<name>/<name>.css` file is read and inlined directly — editing it takes effect on the
  next page load, no `bench build` required (confirmed by inspecting `document.styleSheets`:
  the rule showed up with `href: null`, i.e. an injected `<style>` tag, immediately after an
  edit). But this build's Bootstrap-alike grid lays out `.col-sm-*` columns with flexbox, not
  floats, so a breakpoint override that only sets `width`/`float` on `[class*="col-sm-"]` is
  silently beaten by Bootstrap's own `flex: 0 0 N%` at the same specificity — confirmed via
  `getComputedStyle` showing the pre-override width unchanged. A correct override needs
  `flex: 0 0 <width>` (and `max-width`) alongside `width`.
- **Still open / recommended next**: Phase 3a–3f (real architect floor plans replacing the
  Phase 0 placeholder) is gated on the business actually having IFC/DXF/GLB files per project,
  not on code. Phase 9's own plan doc flags three items as real new scope rather than UI/UX
  polish, deliberately deferred rather than pulled into Phase 9: a downloadable PDF receipt
  per paid schedule row from the buyer portal; an online "Pay Now"/payment-gateway
  integration for buyers (the desk already has "Record Payment" for staff, buyers have no
  self-serve equivalent); and a real "step inside the unit" 2D/3D interior view for the
  Explorer built from actual architect floor plans (this is the same Phase 3a-3f gate above,
  not a substitute for it). No Phase 10 plan doc has been written yet.
- **Hosting**: `realty.baza-boutique.com` (frontend) and `realtyos.baza-boutique.com`
  (backend) DNS A records point at the existing Hostinger VPS (`189.105.51.159`, which
  already hosts another site via the same Traefik reverse proxy — multi-domain is fine). The
  production deployment script (frappe_docker custom-image build + compose stack) is still
  to be handed to the user, who will run it themselves since this sandbox cannot make
  outbound SSH connections.
- **Other Baza-web repos checked for reusable UI/UX** (Dec 2026): `real-estates` and
  `dineflow-os` are empty (no commits); `GemLab`/`dineflow` are thin apps with no design
  system worth borrowing. Don't re-check these on the assumption something changed unless
  the user says so.
