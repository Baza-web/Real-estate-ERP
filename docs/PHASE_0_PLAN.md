# Phase 0 — Projects, Products & Gallery: architecture note

Written before/alongside the Phase 0 build, per `docs/BUILD_PROMPT.md` Section 0's
"first response" rule. Scoped to Phase 0 only (Section 3A); the full-project version of
this note (all phases) should be redone once Phase 1+ starts, since several decisions
below (notably Property Unit) are deliberately partial.

## a) Bench / app structure

```
apps/prime_estate/
  pyproject.toml, requirements.txt, license.txt, README.md
  prime_estate/
    hooks.py, modules.txt, patches.txt, __init__.py
    development/                         <- Frappe module for all Phase 0 DocTypes
      doctype/
        development_project/
        project_location_highlight/      (child)
        project_amenity/                 (child)
        amenity/                         (master)
        project_selling_point/           (child)
        project_faq/                     (child)
        project_document/                (child)
        project_video_link/              (child)
        project_product/
        project_product_finish_option/   (child)
        property_unit/                   (minimal stand-in, see risk R1)
        gallery_item/
        gallery_item_usage/              (child)
        gallery_collection/
        gallery_collection_item/         (child)
    utils/image_processing.py            <- crops, watermark, EXIF, phash, dup-detect
    api/gallery.py                       <- media picker (get_eligible_media)
    www/projects/                        <- public project listing + detail page
    demo.py                              <- bench execute prime_estate.demo.setup
docker/                                  <- frappe_docker compose for ERPNext v16 + HRMS + prime_estate
.github/workflows/ci.yml
```

No core Frappe/ERPNext files are touched. `Development Project` links 1:1 to ERPNext's
standard `Project` doctype (created automatically) rather than adding Custom Fields to
core `Project`, so core stays untouched and Project/Task scheduling still works normally
on it.

## b) Requirement → ERPNext-standard / extend / new

| Requirement (Section 3A) | Treatment |
|---|---|
| Project-level scheduling, tasks | **ERPNext standard** `Project` + `Task` (auto-created 1:1 with Development Project) |
| Project identity/location/facts/commercials/amenities/selling points/docs/SEO | **New DocType** `Development Project` (+ 6 child tables + `Amenity` master) |
| Products sold per project (Studio/1BR/.../Plot/House type) | **New DocType** `Project Product` (+ child `Project Product Finish Option`) |
| Live stock count & price-from per product | **New** computed fields on `Project Product`, driven by `Property Unit` |
| Individual sellable units | **New DocType** `Property Unit` — **minimal subset only** (see Risk R1); full version is Section 3/Phase 1 |
| Gallery media + tagging/rights/consent/approval | **New DocType** `Gallery Item` (+ child `Gallery Item Usage`) |
| Saved media collections | **New DocType** `Gallery Collection` (+ child `Gallery Collection Item`) |
| Image processing (crops, watermark, EXIF, dup-hash) | **New** background job, `utils/image_processing.py`, using Pillow + imagehash |
| Media picker used by Creative Hub (Phase 3b) | **New** whitelisted API `api/gallery.get_eligible_media`; Creative Hub itself is out of scope here |
| Public project page | **New** website routes under `www/projects/` (Frappe website generator, no core change) |
| File storage | **ERPNext/Frappe standard** `File` doctype (via Attach/Attach Image fields) |
| Customers (for gallery consent reference) | **ERPNext standard** `Customer` — reused as-is, no extension needed in Phase 0 |

## c) DocType ERD (Mermaid)

```mermaid
erDiagram
  PROJECT ||--|| DEVELOPMENT_PROJECT : "1:1, ERPNext standard"
  DEVELOPMENT_PROJECT ||--o{ PROJECT_LOCATION_HIGHLIGHT : has
  DEVELOPMENT_PROJECT ||--o{ PROJECT_AMENITY : has
  PROJECT_AMENITY }o--|| AMENITY : references
  DEVELOPMENT_PROJECT ||--o{ PROJECT_SELLING_POINT : has
  DEVELOPMENT_PROJECT ||--o{ PROJECT_FAQ : has
  DEVELOPMENT_PROJECT ||--o{ PROJECT_DOCUMENT : has
  DEVELOPMENT_PROJECT ||--o{ PROJECT_VIDEO_LINK : has
  DEVELOPMENT_PROJECT ||--o{ PROJECT_PRODUCT : offers
  PROJECT_PRODUCT ||--o{ PROJECT_PRODUCT_FINISH_OPTION : has
  PROJECT_PRODUCT ||--o{ PROPERTY_UNIT : "sold as (minimal, Risk R1)"
  DEVELOPMENT_PROJECT ||--o{ GALLERY_ITEM : contains
  PROJECT_PRODUCT ||--o{ GALLERY_ITEM : "tagged to (optional)"
  AMENITY ||--o{ GALLERY_ITEM : "tagged to (optional)"
  GALLERY_ITEM ||--o{ GALLERY_ITEM_USAGE : "usage log"
  GALLERY_ITEM }o--o{ GALLERY_COLLECTION_ITEM : "member of"
  GALLERY_COLLECTION ||--o{ GALLERY_COLLECTION_ITEM : groups
  CUSTOMER ||--o{ GALLERY_ITEM : "consent reference (optional)"
```

## d) Hooks & scheduled jobs

- `doc_events`: none registered on core doctypes in Phase 0 (nothing here needs to hook
  `Project`/`Sales Invoice`/etc. yet — that starts in Phase 1/2). `Gallery Item`'s own
  processing runs from its own controller (`after_insert`/`on_update`), not via `hooks.py`,
  since it's our own DocType.
- `scheduler_events`: **none** in Phase 0. The plan's scheduled jobs (unit-hold
  auto-expiry `*/5 * * * *`, payment reminders, dunning) belong to Phase 2.
- `website_route_rules`: `/projects` → project listing, `/projects/<slug>` → project detail.
- Background job (via `frappe.enqueue`, not cron): `process_gallery_item` — crops,
  watermark, EXIF strip (GPS kept internally), perceptual hash + duplicate detection,
  low-resolution flag. Triggered on `Gallery Item` insert/update when the source image
  changes.

## e) Risks / deliberate scope decisions

- **R1 — Property Unit pulled forward.** The plan's own Phase 0 tests ("price-from
  always equals the cheapest available unit", "products show correct live counts")
  require *some* sellable-unit concept, but `Property Unit` is formally specified in
  Section 3 under Phase 1 (building/floor/area/GeoJSON/status-machine/concurrency/holds).
  Resolution taken here: ship a **minimal** `Property Unit` now — `project`,
  `project_product`, `unit_code`, `status`, `list_price` only — enough to drive the
  computed fields and tests, explicitly *not* including building/floor linkage, areas,
  GeoJSON, the full status machine, or the atomic-hold concurrency logic (`SELECT ...
  FOR UPDATE` + Redis lock), which are real Phase 1/4.2 work and shouldn't be
  half-built now. Phase 1 should extend this DocType, not replace it.
- **R2 — Forward links deferred.** `Gallery Item` tags to `Building`, `Floor` and
  `Construction Milestone` are skipped (those DocTypes don't exist yet); it tags to
  `Development Project`, `Project Product` and `Amenity` only. `Gallery Item Usage` is a
  free-text log (used_in/channel/date) rather than a link to `Social Post`, since that
  DocType is Phase 3b.
- **R3 — Brand is a plain text field.** `Development Project.brand` is `Data`, not a
  Link, until `Creative Brand` ships in Phase 3b.
- **R4 — Smart crop is a stub.** Crops use center-crop, not subject-aware smart
  cropping; flagged as a future enhancement, not a Phase 0 blocker.
- **R5 — AI auto-tagging is a stub.** `ai_suggested_tags` field exists; no vision model
  call is wired in Phase 0 (that's Phase 7, "AI & polish"). Human tagging works today.
- **R6 — Sandbox can run Docker but has no persistent, pre-provisioned bench.** Spinning
  up Frappe/ERPNext v16 + MariaDB + Redis from scratch via `frappe_docker` takes real
  wall-clock time (image pulls, `bench new-site`, asset build). Code is written to be
  bench-correct, but live verification in this session depends on that bring-up
  finishing — reported honestly in the final summary either way.
