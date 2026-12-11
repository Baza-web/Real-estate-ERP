# Phase 4 Plan — Sales Access & Project Dashboard

Prompted directly by the owner's own words: *"If I'm the admin, I will give access for
sales team, sales guy A... if I select him for 1 or 2 or some projects, we will give access
for those projects only. When he clicks on the project in ERP, he will have all the details
in it — what's sold, how much in dollars, and foreign currency exchanges... we will see all
available and sold units... click an available unit, full details with walkthrough video."*

Four pieces, each shippable on its own (tests/lint/migrate/demo/browser-check), same
discipline as every prior phase.

## 4a. Per-project sales access

Frappe's own `User Permission` mechanism already does the hard part for free: every
DocType in this app that links to `Development Project` (Property Unit, Sale Contract,
Site Visit, Unit Booking, Gallery Item, Building, Project Product, Unit Price List) has
**no** `ignore_user_permissions` on that link field, which means a `User Permission`
record scoping a user to Project X automatically filters *all* of those lists/reports for
that user — no custom filtering code needed anywhere.

What this sub-stage actually adds:
- **Sales Executive** role (desk access, read-level on the doctypes above; no access to
  cost/discount-only fields reserved for Sales Manager).
- `services/sales_access.py`: `grant(user, projects)`, `revoke(user, projects)`,
  `list_grants(user)` — thin wrapper over `frappe.permissions.add_user_permission` /
  `remove_user_permission`, same "service function, never edit the table directly" rule
  as every other phase.
- A **"Manage Sales Access"** button on the Development Project form (System
  Manager/Sales Manager only) — same UX pattern as the existing "Grant Portal Access"
  button — opens a dialog to pick one or more users and grant/revoke in one call.

## 4b. Live FX rates

`FX Rate Source` (Phase 1) already exists with a `source: Manual | API` field, but nothing
ever populates the API side — rates are hand-entered. The owner asked for "exact value...
from Google": Google's own FX box isn't a public API and scraping it is fragile and against
its ToS. The first candidate considered was **Frankfurter** (ECB reference rates, free, no
key) — but ECB simply doesn't publish a Sri Lankan Rupee rate at all (it's not one of the
~30 currencies ECB tracks), so Frankfurter can't give an LKR number no matter how it's
called. This instead fetches from **open.er-api.com** (free, no key, no rate limit, updated
daily, backed by a published open-data exchange-rate set that *does* include LKR) — the
same kind of mid-market number Google's own widget shows, from a source that actually has
the rate we need.

- `services/fx.py`: `refresh_rates(currencies=["USD","EUR","GBP","AUD"])` — calls
  `open.er-api.com/v6/latest/LKR`, writes one `FX Rate Source` row per currency with
  `source="API"`, `effective_from=today`.
- Daily `scheduler_events` entry (same pattern as reminders/invoicing).
- `services/fx.py: convert(amount_lkr, to_currency)` — reads the latest rate via the
  existing `rates.get_fx_rate()`, used by the dashboard below.
- A manual "Refresh Rates Now" action for before a client call.

## 4c. Project Dashboard

A Desk page (`/app/project-dashboard/<project>`), linked from a "View Dashboard" button
on the Development Project form:
- Unit counts and value **by status** (Available / Held / Reserved / Booked / Agreement
  Signed / Registered / Handed Over), value = sum of `list_price` (available) or
  `agreed_price` (sold, from Sale Contract).
- A **currency dropdown** (LKR/USD/EUR/GBP/...) that re-renders every value through
  `fx.convert()` — switching while on a call with a buyer who asks "in Euro?".
- Clicking a status card opens the standard Property Unit list, pre-filtered — reusing
  Frappe's own list view rather than building a parallel one.
- Respects User Permissions automatically (4a) — a scoped Sales Executive only ever sees
  their granted project(s) in the project picker.

## 4d. Unit walkthrough video

`Gallery Item` already has `video_url` and `media_type: Video` — built in Phase 0, never
surfaced anywhere. This wires it up:
- Property Unit form: a dashboard HTML block showing the unit's photos plus an embedded
  player for its `Video` gallery item(s), if any exist and are `Approved for Use`.
- Same guest-data discipline as the public Explorer: this block is desk-only (staff), no
  change to what guests/buyers see.

## Test plan

- 4a: a Sales Executive scoped to Project X cannot see Project Y's units/contracts in a
  list or via `frappe.get_doc`; can see Project X's; `grant`/`revoke` are idempotent.
- 4b: `convert()` with a known mocked rate produces the expected amount; a currency with
  no fetched rate yet returns `None`, never a guessed number.
- 4c: dashboard summary counts/values match hand-computed totals from demo data, in LKR
  and in a converted currency.
- 4d: a unit with an approved Video gallery item renders a player; a unit with none shows
  nothing (never a broken embed).
