# Phase 8 Plan — Cancellation, Transfer, and the Explorer QR loop

Closes out the three items left open in `CLAUDE.md`'s "Still open / recommended next"
section after Phase 7: the Explorer front-end never reads a `?unit=`/`?contract=` query
param (so a scanned Phase 6d QR code lands on the plain Explorer, nothing auto-opens), and
cancellation/forfeiture + unit-transfer flows don't exist at all (`docs/BUILD_PROMPT.md`
4.4.6: "Cancellation: forfeiture calc → approval → credit note / refund Payment Entry →
reverse recognised revenue → unit back to Available. Transfer: move contract to new unit,
carry receipts, regenerate schedule."). Three independently-shippable sub-stages, per house
style.

## 8a — Explorer QR deep-link wiring

Small, self-contained; finishes the dangling thread from Phase 6d.

- `public/js/explorer.bundle.js`'s `main()`: after `window.__peExplorer = new Explorer(...)`,
  read `new URLSearchParams(window.location.search)` for `unit` and `contract`. If `unit` is
  present, fetch `get_unit(unit_code)` (already guest-safe, already used elsewhere in this
  file) and call `showUnit()` automatically -- same call path a manual plot click already
  uses, nothing new on the Python side. If `contract` is also present, additionally fetch
  `prime_estate.services.unit_qr.get_contract_status` (already whitelisted/guest-safe/tested
  since Phase 6d, just never called from the front end) and extend the unit panel's rendered
  HTML with a "Your Contract" block: agreed price, paid to date, next due date/amount.
  `get_contract_status` already returns `None` for a bad/cancelled contract -- that case
  renders nothing extra, not an error.
- No new service code, no new doctype, no new tests beyond a browser-check (the underlying
  `get_unit`/`get_contract_status` functions already have full test coverage).

## 8b — Contract Cancellation (forfeiture)

- New submittable doctype `Contract Cancellation` (`sales_pipeline` module, next to
  `Sale Contract`): `sale_contract` (Link, required), fetched read-only `unit`/`customer`/
  `agreed_price`, `cancellation_date` (default today), `reason` (Small Text),
  `paid_to_date` (computed in `validate()` from the contract's own Payment Schedule --
  never a user-entered number), `forfeiture_percentage` (Percent, defaulting from the new
  `Company.default_forfeiture_percentage` custom field, editable per-case before submit),
  `forfeited_amount`/`refundable_amount` (computed, read-only), `refund_payment_entry`
  (Link, set once processed), `revenue_reversal_journal_entry` (Link, set once processed).
- `services/cancellation.py`:
  - `compute(doc)` (called from `validate()`, same shape as `revenue_run.compute()`):
    `paid_to_date` = sum of the Sale Contract's `schedule` child rows' `paid_amount`;
    `forfeited_amount` = `paid_to_date * forfeiture_percentage / 100`; `refundable_amount`
    = the remainder. Blocks (`frappe.throw`) a Sale Contract whose unit is already
    `Registered`/`Handed Over` -- `services.unit_status.TRANSITIONS` already has no path
    back from those, so this is surfacing that existing rule with a clear message, not a
    new one.
  - `process(doc)` (called from `on_submit`, i.e. submitting *is* the approval step, same
    pattern this app already uses for Sale Contract/Revenue Run/Progress Claim rather than
    inventing a separate Workflow doctype):
    1. If `refundable_amount` > 0, post a submitted Payment Entry (type "Pay", party
       Customer, paid *from* the Contract Liability account, paid *to* the company's
       default bank/cash account) -- a cash refund, not a credit note, since no open
       Sales Invoice balance necessarily remains to credit against.
    2. If `forfeited_amount` > 0, post a submitted Journal Entry debiting the Contract
       Liability account and crediting a (lazily-created, same pattern as
       `services/invoicing.py`'s `_get_or_create_contract_liability_account()`) "Forfeited
       Deposit Income" account for that amount.
    3. If the contract's Revenue Contract has `cumulative_revenue_recognized` > 0, post a
       reversing Journal Entry for exactly that contract (debit Revenue, credit
       Contract Liability/Contract Asset in the same proportion `revenue_run.py`'s own
       `post()` already splits on), then zero both cumulative fields on the Revenue
       Contract -- reusing `revenue_run.py`'s own (underscored, already cross-imported by
       that same module from `services/invoicing.py`) account helpers rather than
       redefining them.
    4. `doc.db_set("sale_contract" ...)`-style linkage set, then `sale_contract.cancel()`
       -- which already runs the existing `on_cancel()` (release unit to Available, mark
       Revenue Contract `Cancelled`, void any Pending/Approved Commission Entry). Contract
       Cancellation doesn't re-implement any of that.
  - `Contract Cancellation.on_cancel` throws -- cancelling a *processed* cancellation
    (un-forfeiting, restoring the old contract) is out of scope for this phase.
- Desk: a "Cancel Contract" button on the Sale Contract form (visible once submitted, not
  yet cancelled) that creates a new Contract Cancellation pre-filled with that contract.

## 8c — Unit Transfer

- New submittable doctype `Unit Transfer` (`sales_pipeline` module): `sale_contract`
  (Link, required, must be submitted/not cancelled), fetched read-only `from_unit`, `to_unit`
  (Link to Property Unit, required, must be `Available` and `active`), `transfer_date`
  (default today), `reason` (Small Text), `new_agreed_price` (Currency, optional --
  blank means "unchanged").
- `services/unit_transfer.py`:
  - `validate(doc)`: throws if `to_unit` isn't `Available`/active, or if `to_unit ==
    from_unit`.
  - `execute(doc)` (`on_submit`, i.e. submitting is the approval step, same as 8b):
    1. `unit_status.release_to_available(doc.from_unit, "Unit Transfer", doc.name)` --
       the old unit frees up for resale.
    2. `unit_status.advance_to(doc.to_unit, "Agreement Signed", "Unit Transfer", doc.name)`
       -- walks the new unit along the existing `COMMITTED_SALE_PATH`, no new status-machine
       code.
    3. `contract.db_set("unit", doc.to_unit)` and, if `new_agreed_price` is set,
       `contract.db_set("agreed_price", doc.new_agreed_price)`.
    4. Regenerate the *unpaid* tail of the schedule only: any `Sale Contract Payment
       Schedule` row that already has a `sales_invoice` is left exactly as-is ("carry
       receipts" -- what's already been invoiced/paid against the old unit stays invoiced/
       paid); every row *without* one is deleted and rebuilt from
       `sale_contract.generate_schedule()`'s own machinery against the (possibly new)
       agreed price, keeping the already-invoiced rows' totals out of the regenerated
       portion.
    5. Re-save the linked Revenue Contract (`.save(ignore_permissions=True)`, no field
       changes needed) so its own `fetch_from` fields (`unit` from `sale_contract.unit`,
       `building` from `unit.building`) pick up the change the normal Frappe way --
       `cumulative_revenue_recognized`/`cumulative_cost_of_sales_recognized` carry forward
       unchanged (the buyer's recognised-to-date position doesn't reset just because the
       underlying unit changed).
  - Same documented gotcha as Sale Contract cancellation already carries: the *old* unit's
    `Unit Booking` record is left untouched (still `Booked`), for the same reason --
    nothing here deletes or re-points it.
  - `Unit Transfer.on_cancel` throws -- same reasoning as 8b.
- Desk: a "Transfer Unit" button on the Sale Contract form (visible once submitted, not
  cancelled) that creates a new Unit Transfer pre-filled with `from_unit`.

## Demo data / tests (all three sub-stages)

- `demo.py`: one demo cancellation (booked-but-not-yet-registered unit, partial payment,
  default forfeiture %) and one demo transfer (an "upgrade" from a smaller to a larger demo
  unit), matching `docs/BUILD_PROMPT.md`'s own demo-data spec ("60 contracts ... 2
  cancellations, 1 transfer" -- scaled down to this app's existing smaller demo dataset,
  still exercising both flows at least once).
- Tests: forfeiture math (zero paid → zero forfeited/refundable; partial paid → correct
  split; a `Registered`/`Handed Over` unit can't be cancelled this way); the revenue-reversal
  JE only posts when there's actually something to reverse; transfer moves `unit_status`
  correctly on both units, carries an already-invoiced schedule row unchanged, regenerates
  only the unpaid tail, and the Revenue Contract's `building`/`unit` fetch correctly after a
  cross-building transfer.
