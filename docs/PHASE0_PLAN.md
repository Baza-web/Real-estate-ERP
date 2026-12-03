# Phase 0 Plan — Project Catalogue, Project Gallery, Public Pages, Unit Explorer

Status at the start of this phase: the repository contained only `docs/BUILD_PROMPT.md`.
No `prime_estate` app, no DocTypes, no tests existed, despite the master prompt's status
table describing Phase 0/1 as already merged. This plan (and everything built from it)
treats Phase 0 as starting from zero, per the project owner's confirmation.

## Scope (Section 3A of the build prompt)

- `Amenity` master.
- `Development Project` (website-published, drives `/projects/<slug>`).
- Child tables on Development Project: nearby places, amenities, selling points, FAQs,
  video links.
- `Project Product` (Studio/1BR/2BR/.../Plot/House types), with computed price-from/to
  and live availability counts.
- `Property Unit`, in a deliberately narrower form than Section 3's full spec (see
  "Deviations" below) — enough to back live stock counts, the catalogue, and the explorer.
- `Project Gallery` as a standalone `Gallery Item` DocType (not a child table — it needs
  file storage, background processing and independent search/approval), plus
  `Gallery Collection` and `Media Consent`.
- `services/`: `unit_status.py` (introduces `transition()` now, Phase 1 adds the atomic
  hold/lock machinery on top of it), `structure.py`, `pricing.py`, `explorer.py`
  (incl. `public_unit()`), `floorplan.py`, `media.py`, `picker.py`.
- Public website: project listing page, project detail page (black/gold per the design
  system), and the `/explore/<slug>` 3D/2D explorer.
- Demo data (`prime_estate.demo.setup`) and `IntegrationTestCase` tests for the Phase 0
  acceptance list.

## ERPNext reuse vs. new

| Need | Approach |
|---|---|
| Project/task backbone | `Development Project` auto-creates and links a standard ERPNext `Project` (1:1, `erp_project` field) on insert, so later phases (construction, budgets) have something to hang off. We do not duplicate Project's task/Gantt features. |
| Company | Plain `Link` to ERPNext `Company`. No new Company doctype. |
| Everything else in Section 3A | New DocTypes in `prime_estate`, since nothing in ERPNext core models a real-estate project catalogue, gallery or unit. |

No ERPNext core files are modified. All new fields live on new DocTypes.

## Deliberate deviations from the full Section 3 / 3A spec (flagged per rule D.5)

The full spec describes `Property Unit`, `District`, `Statutory Approval`, pricing and the
floor-plan engine as they will look once *all* phases are built. Building all of that now
would violate rule D.10 ("one phase at a time") and reach into Phase 1/2/3 scope. Concretely,
in Phase 0:

1. **No `Building`/`Floor` DocTypes yet** (Phase 1 "Foundation"). `Property Unit` instead
   carries plain `building_label` (Data) and `floor_no` (Int) fields for grouping/display.
   Phase 1 will add real `Building`/`Floor` and migrate these via a patch.
2. **No guarded unit status machine / holds / `Unit Status Log`** (Phase 1). `Property Unit.status`
   is a plain Select field. `services/unit_status.transition()` exists now (so the call sites
   and signature are stable for Phase 1), but today it only validates the enum and writes the
   field directly — no locking, no hold expiry, no log. This is called out in the code and in
   the test suite as a known Phase 1 upgrade point.
3. **No Unit Price List / pricing engine / discount workflow** (Phase 2 "Sell"). `Property
   Unit.list_price` is a plain Currency field set directly on the unit. `services/pricing.py`
   only aggregates "price-from" = MIN(list_price) over available, active units of a product/
   project — it does not compute floor-rise, view premiums, or discounts.
4. **No `District` master / Sri Lanka module** (Phase 1). `Development Project.district` is a
   plain Select with the 25 Sri Lankan district names. Phase 1 will convert it to a `Link` via
   a patch once the Sri Lanka module lands.
5. **No `Statutory Approval` DocType** (Land & Legal, Phase 6). `Development Project.approvals`
   is a free-text field for now.
6. **No `Floor Plan Model` / `floorplan_engine` (Section 5.1)** (Phase 3). `services/floorplan.py`
   generates a simple procedural room layout (rectangle-per-room from bedroom count) purely so
   the explorer has something to render for "furnished 3D floor plans" — it is explicitly not
   the House3D-derived engine; that is Phase 3 scope and will replace this module wholesale.
7. **3D explorer is generated/stylised geometry**, per the master prompt's own honesty rule:
   procedural towers (box-per-floor) and procedural room boxes, not real architect models.
   Day/dusk/night lighting, click-to-inspect unit panel (via `explorer.public_unit`), a
   basic walk mode (pointer-lock, no wall collision yet — that needs the Phase 3 floor-plan
   engine), and a 2D canvas fallback when WebGL is unavailable.
8. **AI auto-tagging on gallery upload is a heuristic placeholder** (filename/EXIF-based
   keyword guesses), explicitly marked `tags_confirmed = 0` until a human confirms. No real
   vision model is wired up in this phase.
9. **Social/Blog/Creative Hub does not exist yet** (Phase 3b/3c) — `services/picker.py` is
   built now (Section 3A requires the gallery to be picker-ready) but nothing consumes it yet
   except the public project page's hero image selection.

## Hooks & background jobs

- `Property Unit`: `validate` enforces status enum + `transition()`; `on_update`/`on_trash`
  trigger `pricing.recompute_product` and `pricing.recompute_project` (direct call, cheap
  aggregate query — not enqueued, Phase 0 data volumes are small).
- `Gallery Item`: `after_insert` enqueues `media.process_gallery_item` (short queue) — crops,
  EXIF strip (GPS kept internally before stripping), perceptual hash + duplicate flagging,
  resolution check, orientation detection.
- `scheduler_events`: none required yet (hold expiry is Phase 1).

## Risks / open questions for the owner

- Real project data, floor plans and 3D models are still outstanding (per Section E "what the
  owner will supply"); all demo content is clearly placeholder.
- Rates/legal values don't apply to Phase 0 (no Sri Lanka module yet).
- Running a full Frappe v16 + ERPNext v16 bench inside this cloud container required manual
  environment setup (MariaDB, redis, a non-root `frappe` system user, CA bundle wiring for
  `uv`/pip through the session's egress proxy) since none of it pre-existed. That setup is not
  part of the app and is not committed to the repo.

## Test plan

`IntegrationTestCase` coverage for the Section 3A acceptance list:

- Price-from on a Project Product always equals the cheapest *available* unit's list price.
- Price-from/to on a Development Project aggregate correctly across its products.
- Products report correct live available/total counts.
- `picker.get_gallery_items()` excludes: not-Approved items, expired usage rights, wrong
  channel, and items with people but no (or expired) consent.
- An item flagged `is_artist_impression` always carries the disclaimer wherever `media.py`
  renders a caption/alt text for it.
- Crop variants (1:1, 4:5, 9:16, 16:9) are generated on upload.
- Duplicate detection flags a near-identical re-upload via perceptual hash.
- `services/explorer.public_unit()` never leaks `list_price` when unit is hidden, hold
  metadata, or internal notes.
