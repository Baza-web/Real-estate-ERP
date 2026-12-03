# Phase 1 Plan — Foundation

The master prompt's status table (`C. Where the project stands`) claims Phase 1 is already
done (PR #2), describing: "Building and Floor records, guarded unit status machine, atomic
holds with expiry, insert-only Unit Status Log, 4-second live explorer, Sri Lanka module
(dated tax and payroll settings, stamp duty, APIT, foreign ownership rules, districts),
developer accounts, accounting dimensions for Property Unit and Building, 46 tests." Same as
Phase 0, this is built from zero against that description, used here as the acceptance list
rather than taken as already true.

## Scope (the status table's "1 Foundation" row)

1. `Building` and `Floor` DocTypes (module `Development`), linked from `Property Unit`,
   replacing the Phase 0 `building_label`/`floor_no` placeholders via a data-migration patch.
2. The guarded unit status machine (4.1) and atomic holds (4.2): an explicit transition graph,
   `SELECT ... FOR UPDATE` row locking plus a `frappe.cache.lock` fast guard, hold expiry via a
   5-minute cron, an insert-only `Unit Status Log`, and `frappe.publish_realtime` on every
   transition.
3. Guest-safe live updates for the public explorer: a cheap version/counter endpoint polled
   every ~4 seconds (per the "lessons learned" rule that anonymous visitors get polling, not
   realtime push).
4. `Accounting Dimension` records for `Property Unit` and `Building` (ERPNext stock doctype;
   scaffolding only — no GL postings exist until Phase 2).
5. A real `District` Link doctype replacing Phase 0's hardcoded Select, with a migration patch.
6. The Sri Lanka module: `LK Tax Setting`, `LK Payroll Setting`, `Foreign Ownership Rule`,
   `FX Rate Source`, and `sri_lanka/rates.py` as the one place dated config is read from.
7. A `company_type` Custom Field on ERPNext `Company` ("developer accounts" in the status
   table — see deviation 4 below for how this phrase was interpreted).
8. Demo data and tests for all of the above.

## ERPNext reuse vs. new

| Need | Approach |
|---|---|
| Buildings/floors structurally | New `Building`/`Floor` DocTypes linked to `Development Project` — ERPNext's `Project`/`Task` model tasks, not physical structure, so nothing to reuse there. |
| Unit tracking in accounts | Stock ERPNext `Accounting Dimension` doctype — just two new dimension records, no new doctype. |
| Company types | Stock ERPNext `Company` + one new Custom Field, not a new doctype. |
| Dated tax/payroll config | New `prime_estate` DocTypes (`LK Tax Setting` etc.) — ERPNext's own tax template doctypes are transaction-facing, not a place to store Sri Lanka's dated statutory rates for later phases to read. |
| Locking pattern | `frappe.db.get_value(..., for_update=True)` + `frappe.cache.lock(frappe.cache.make_key(...))`, per the master prompt's own "lessons learned" section — not a new mechanism. |

No ERPNext core files are modified. All new fields live on new DocTypes or one Custom Field.

## Deliberate deviations from the status table's claimed Phase 1 scope

1. **No `Development Phase` DocType.** The status table's Phase 1 row only mentions
   "Building and Floor records" — `Development Phase` (construction staging) overlaps with
   Phase 5's `Construction Milestone` and isn't needed by anything built so far. Deferred.
2. **No `Unit Hold` business DocType.** Section 3 lists `Unit Hold` under "Sales (module:
   Sales Contracts)", and Phase 2's own description says the "Sales Console for agents (hold,
   reserve, quote)" will use "the Phase 1 API" — i.e. a `Unit Hold` *document* is a Phase 2
   sales-side concern that calls into this phase's guarded `transition()`, not something this
   phase creates itself. Phase 1 only adds the hold *fields* (`held_by`, `hold_expiry`,
   `hold_reason`) directly on `Property Unit`, per Section 3's own Property Unit field list.
3. **Sri Lanka module is dated config + one wired integration point, not full fixtures.**
   Built: `LK Tax Setting` (VAT, SSCL, WHT, stamp duty slabs), `LK Payroll Setting` (EPF/ETF
   percentages; APIT modelled as a dated bracket child table but seeded with placeholder,
   explicitly-unverified values — rule D.5 forbids marking rates Verified, and there is no real
   payroll running yet to validate them against), `Foreign Ownership Rule` (wired into
   `Development Project` for land-type projects — a concrete, testable integration point), and
   `FX Rate Source`. **Not built:** a Sri Lankan chart-of-accounts template, HR `Salary
   Component` fixtures (EPF 8/12, ETF 3, APIT), and a VAT invoice print format. These are real
   `hrms`/ERPNext fixture work with no payroll run or invoice flow yet to exercise them — Phase
   4 (Revenue) and Phase 6 (HR/payroll) are where they attach to something real. Building them
   now would be config nobody can verify works.
4. **"Developer accounts" interpreted narrowly.** The status table names this with no further
   detail anywhere else in the spec. The one concrete reference to it — Section 2's mapping
   table, "Company type (Land Co., Apartments PLC, Port City SPV)" — is what's built: a
   `company_type` Select Custom Field on ERPNext `Company`. A broader reading (literal staff
   user accounts for a "Developer" role) isn't attempted since nothing in this phase has a
   screen or permission boundary for such a role yet; Phase 2's Sales Console and Phase 6's HR
   module are where real staff roles start to matter.
5. **4-second live explorer: guest polling built, authenticated realtime push only wired
   server-side.** `services/unit_status.transition()` now calls `frappe.publish_realtime`
   unconditionally (so Phase 2's Sales Console can subscribe to it directly), but no page in
   this phase is a signed-in staff screen for the explorer — `/explore/<slug>` is a guest `www`
   page. Building a realtime-consuming frontend for a role/screen that doesn't exist yet would
   be building ahead of the phase it belongs to (Phase 2 Sales Console). The explorer frontend
   change in this phase is the guest-safe version-polling path only.
6. **Unit Status Log has no desk report/dashboard.** It exists as an insert-only audit trail
   (immutable via its controller), queryable like any DocType, but no custom report or
   dashboard chart is built for it yet — nothing in this phase's acceptance list asks for one.

## New DocTypes

- **`Building`** (module `Development`): `project` (Link Development Project, reqd),
  `building_name` (Data, reqd), `building_type` (Select: Tower/Block/Standalone), `total_floors`
  (Int).
- **`Floor`** (module `Development`): `building` (Link Building, reqd), `floor_no` (Int, reqd),
  `floor_label` (Data, e.g. "Ground", "Mezzanine" — optional override for display).
- **`Unit Status Log`** (module `Project Catalogue`, alongside `Property Unit`): `unit` (Link
  Property Unit), `old_status`, `new_status`, `reference_doctype`, `reference_name`, `user`,
  `timestamp`. Insert-only: `on_update`/`on_trash` raise in the controller.
- **`District`** (module `Sri Lanka`): `district_name` (Data, autoname), `province` (Select).
  Seeded with the same 25 districts Phase 0 hardcoded as a Select.
- **`LK Tax Setting`** (module `Sri Lanka`): `effective_from` (Date, reqd), `vat_rate` (Percent),
  `vat_registration_threshold` (Currency), `sscl_rate` (Percent), `sscl_threshold` (Currency),
  `wht_rate` (Percent), `stamp_duty_slabs` (child table: `slab_from`, `slab_to`, `rate_percent`).
- **`LK Payroll Setting`** (module `Sri Lanka`): `effective_from` (Date, reqd), `epf_employee_percent`,
  `epf_employer_percent`, `etf_percent`, `apit_brackets` (child table: `bracket_from`,
  `bracket_to`, `rate_percent`, all flagged in the description as unverified placeholders).
- **`Foreign Ownership Rule`** (module `Sri Lanka`): `effective_from` (Date, reqd),
  `block_freehold_land_to_foreigners` (Check, default 1), `require_remittance_proof_for_condos`
  (Check, default 1), `notes`.
- **`FX Rate Source`** (module `Sri Lanka`): `currency` (Link Currency), `rate` (Float),
  `effective_from` (Date, reqd), `source` (Select: Manual/API — only Manual is used this phase).

## Changed DocTypes

- **`Property Unit`**: add `building` (Link Building), `floor` (Link Floor), `held_by` (Link
  User), `hold_expiry` (Datetime), `hold_reason` (Small Text). `building_label`/`floor_no` stay
  (now descriptions note they're kept only as denormalized display/back-compat fields, synced
  from `floor` on save) rather than being dropped, since `structure.py`'s floor-grouping code
  and the already-shipped explorer bundle read them; the patch backfills `building`/`floor` from
  them and keeps them in sync going forward via `Property Unit.validate()`. `status` options
  expand to the full 4.1 state graph.
- **`Development Project`**: `district` becomes `Link` to `District` (was Select). A patch
  converts existing rows by matching the Select string to a `District` record of the same name.

## Hooks & background jobs

- `scheduler_events["cron"]["*/5 * * * *"]`: `unit_status.expire_holds()` — finds
  `status="Held"` units past `hold_expiry` and transitions each back to `Available`.
- `unit_status.transition()`: now locks the row, validates the transition graph, writes
  `Unit Status Log`, publishes `frappe.publish_realtime("unit_status", {...})`. Signature is
  unchanged from Phase 0 (`unit, new_status, reference_doctype=None, reference_name=None`) per
  rule D.6 — no call site needs to change.
- `explorer.get_version(slug)` (new, `allow_guest=True`): returns a single integer (max of the
  project's units' `modified` epoch) the explorer bundle polls every 4s.

## Patches

- `prime_estate.patches.v1_0.migrate_property_unit_building_floor` — for every `Property Unit`
  with a `building_label`, find-or-create a `Building` (`project` + `building_name`), then
  find-or-create a `Floor` under it for the unit's `floor_no`, and set `building`/`floor`.
- `prime_estate.patches.v1_0.create_district_master_and_relink` — creates the 25 `District`
  records, then for every `Development Project`, sets `district` (now Link) by matching the old
  Select string.
- `prime_estate.patches.v1_0.create_accounting_dimensions` — creates `Accounting Dimension`
  records for `Property Unit` and `Building` if they don't already exist.

## Risks / open questions for the owner

- APIT brackets and stamp duty slabs are placeholder numbers, clearly marked unverified —
  real values must come from the owner/accountant before Phase 4/6 rely on them for real money.
- The atomic-hold mechanism is tested under this phase's own test harness (threads against a
  single test site); real concurrent-user load in production should be re-verified once the
  Sales Console (Phase 2) is the thing actually calling it.
- `frappe.publish_realtime` is wired but has no consumer yet — worth confirming in Phase 2 that
  the event name/payload shape (`"unit_status"`, `{unit, new_status, project}`) is what the
  Sales Console actually wants before that phase builds its listener.

## Test plan

- `Building`/`Floor`: creating units under them groups correctly in `structure.get_towers()`.
- Status machine: every legal transition in the 4.1 graph succeeds; every illegal one
  (e.g. `Available -> Handed Over` directly) is rejected without changing the unit.
- **Concurrency test from the spec verbatim:** 50 concurrent hold requests on the same unit ->
  exactly 1 succeeds.
- Holding a unit sets `held_by`/`hold_expiry`; the 5-minute cron job expires a unit whose
  `hold_expiry` has passed back to `Available` and clears the hold fields.
- `Unit Status Log` is append-only: attempting to edit or delete an existing row raises.
- `explorer.get_version()` changes after any unit transition on that project and only that
  project.
- `Accounting Dimension` records for `Property Unit` and `Building` exist after migrate.
- `District`: the migration patch leaves every pre-existing `Development Project.district`
  pointing at a `District` record with the same name as its old Select value.
- `sri_lanka.rates`: each `get_*` lookup returns the record with the latest `effective_from` on
  or before a given date, never a future-dated one.
- `Development Project` with `project_type="Land"` and foreign buyer fields reflects the active
  `Foreign Ownership Rule`'s `block_freehold_land_to_foreigners` flag.
