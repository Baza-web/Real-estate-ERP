# prime_estate

Custom Frappe app, built on **ERPNext v16**, that turns ERPNext into an end-to-end ERP
for a Sri Lankan real estate developer selling land plots, houses and condominium
apartments on instalment plans to local, diaspora and foreign buyers.

Full specification: [`docs/BUILD_PROMPT.md`](../../docs/BUILD_PROMPT.md).
Phase 0 architecture note: [`docs/PHASE_0_PLAN.md`](../../docs/PHASE_0_PLAN.md).

## Status

**Phase 0 — Projects, Products & Gallery** (Section 3A of the build prompt):

- `Development Project` (+ location, amenity, selling point, FAQ, document and video
  child tables, and an `Amenity` master)
- `Project Product` (+ finish options), with computed `price_from`/`price_to`/unit counts
- `Property Unit` — a deliberately minimal stand-in; see Risk R1 in `PHASE_0_PLAN.md`
- `Gallery Item` (+ usage log) and `Gallery Collection`, with background image
  processing (crops, watermark, EXIF strip, perceptual-hash duplicate detection) and a
  media-picker API (`prime_estate.api.gallery.get_eligible_media`)
- A public project listing/detail page under `/projects`
- Demo data loader: `bench execute prime_estate.demo.setup`

Everything else in `BUILD_PROMPT.md` (land bank, pricing engine, sales contracts,
revenue recognition, construction, the Unit Explorer, Creative Hub, Sri Lanka regional
module, etc.) is **not yet built** — those are later phases.

## Installing locally

See [`docker/README.md`](../../docker/README.md) for a `frappe_docker`-based setup that
brings up MariaDB, Redis, ERPNext v16, HRMS and this app together, creates a site, and
loads the Phase 0 demo data.

## Running tests

```
bench --site <site> run-tests --app prime_estate
```
