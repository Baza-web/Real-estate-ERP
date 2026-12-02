# Phase 1 — Foundation

Scope: Sri Lanka setup, buildings and floors, the unit status machine, atomic holds, the audit trail, and a faster live explorer. Brief: `docs/PHASE1_PROMPT.md`.

## What was added

| Area | DocTypes / code |
|---|---|
| Structure | `Building` (`{project}-{name}`), `Floor` (`{building}-F{n}`); `Property Unit.building` and `floor_ref` are now links. `services/structure.py` |
| Status | `services/unit_status.py` — one `TRANSITIONS` table, `transition()`, `allowed_actions()`, `expire_holds()` |
| Holds | `Unit Hold` (`HOLD-.YYYY.-.#####`), `Estate Settings` (hold hours 48, max 5 active holds per agent) |
| Audit | `Unit Status Log` — insert-only, one row per transition |
| API | `prime_estate.api.unit.{allowed_actions, act, hold, release, history}`, `prime_estate.api.explorer_version` |
| Sri Lanka | `LK District`, `LK Tax Setting` (+ stamp duty slabs), `LK Payroll Setting` (+ APIT slabs), `Foreign Ownership Rule`, `BOI Visa Tier`; `sri_lanka/rates.py`, `accounts.py`, `setup.py` |
| Accounting | Accounting dimensions **Property Unit** and **Building**; `accounts.setup_company(company)` adds developer accounts and VAT templates |
| Roles | Sales Agent, Legal Officer, Director (plus ERPNext's Sales Manager and Projects Manager) |

## Status machine

```
Available ─hold→ Held ─reserve→ Reserved ─book→ Booked ─sign_agreement→ Agreement Signed ─register→ Registered ─hand_over→ Handed Over
Available ─reserve→ Reserved          Held ─release/expire→ Available    Held ─book→ Booked
Available ─block→ Blocked ─unblock→ Available
Held / Reserved / Booked / Agreement Signed ─cancel→ Cancelled ─reopen→ Available
```

| Action | Who | Reason needed |
|---|---|---|
| hold, reserve | Sales Agent, Sales Manager, Director | no |
| release | the agent who holds it, or a manager | no |
| expire | system (every 5 minutes) | — |
| book | Sales Manager, Director | no |
| sign_agreement | Legal Officer, Sales Manager, Director | no |
| register | Legal Officer, Director | no |
| hand_over | Projects Manager, Director | no |
| block, unblock | Sales Manager, Director, Estate Catalogue Manager | block only |
| cancel, reopen | Sales Manager, Director | yes |

System Manager can do everything. An agent can only release or reserve a unit they hold themselves.

`services/unit_status.py` is the source of truth; this table is a summary.

Rules that hold everywhere:

- `status` is read-only. Saving a unit with a changed status, or inserting one that is not Available, is rejected. Only `transition()` may change it.
- `transition()` takes a Redis lock on the unit, then a database row lock (`SELECT … FOR UPDATE`), checks the move and the role, saves, writes the log row, and publishes a `unit_status` realtime event after commit.
- Holds and log rows cannot be created, edited or deleted by hand. A unit with history cannot be deleted.

## Live explorer

The public explorer asks `explorer_version` every 4 seconds (one small indexed query) and fetches statuses only when the version changes. Signed-in staff also receive the `unit_status` push. The public payload is unchanged apart from `Cancelled → unreleased`.

## Sri Lanka settings

Rates are rows with an `effective_from` date; `rates.get(doctype, date)` returns the row in force on that date. Nothing is hard-coded in logic.

**Every seeded value is a starting point marked "Unverified".** VAT, SSCL, stamp duty, EPF/ETF, APIT and the foreign ownership rules must be confirmed by a Sri Lankan tax and legal adviser, then ticked Verified, before any real transaction relies on them.

## Migration

`patches/v0_2/link_units_to_buildings_and_floors.py` creates a Building and Floors from each unit's old text building and floor number and links the unit. It is safe to run twice.

## Deviations from the brief

1. The numeric `floor` field stays on the unit, fetched from the Floor record, so existing sorting, filters and the explorer keep working.
2. Developer accounts are added on top of ERPNext's standard chart by `setup_company`, not shipped as a separate chart template. A full chart should be agreed with the company's accountant.
3. Anonymous visitors get 4-second version polling instead of a socket push. Frappe's realtime server needs a signed-in session; opening it to the public is a security decision left for later.
4. ERPNext's existing Sales Manager and Projects Manager roles are reused instead of new look-alike roles.

## Tests

46 tests (`bench --site <site> run-tests --app prime_estate`). Phase 1 adds, among others: 50 parallel holds on one unit give exactly one winner; direct status edits are rejected; one log row per transition; log and holds are insert-only; hold expiry; role rules; dated rate lookup; stamp duty and APIT arithmetic; foreign buyer rules; idempotent company setup and accounting dimensions.

## Known limits

- Tax, payroll and legal values are unverified (see above).
- Deleting many documents queues one background job each; a site without a running worker can fill its queue (`bench purge-jobs`).
- No sales documents yet: reserve, book and the later steps are bare status moves until Phase 2 attaches reservations, payments and agreements.
- Admin screens are stock ERPNext forms.
