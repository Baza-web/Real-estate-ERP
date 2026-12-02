# Phase 0 plan — Projects, Products & Project Gallery

Source of truth for requirements: [`BUILD_PROMPT.md`](BUILD_PROMPT.md), Section 3A.

## 1. Bench / app structure

```
frappe-bench/
  apps/
    frappe        (version-16)
    erpnext       (version-16)
    prime_estate  ← this repository (repo root = Frappe app)
```

```
real-estate-erp/                 (repo root)
  pyproject.toml                 app metadata + Python deps (Pillow, numpy)
  prime_estate/
    hooks.py                     doc_events, scheduler, website routes, fixtures
    modules.txt                  "Estate Catalogue" (Phase 0); later phases add modules
    estate_catalogue/            ← Phase 0 module
      doctype/
        catalogue_settings/      (Single) disclaimer text, ad min resolution, duplicate threshold, watermark, AI tagging toggle
        amenity/                 master list (pool, gym, …) with icon + category
        development_project/     project profile, WebsiteGenerator → /projects/<slug>
        project_distance/        child: key places + km/minutes
        project_amenity/         child: amenity + note + gallery image
        project_selling_point/   child: USPs
        project_faq/             child: Q&A
        project_video/           child: YouTube / drone / walkthrough / 360 links
        project_product/         Studio, 1BR, 2BR, Penthouse, Plot, House types…
        product_specification/   child: spec item + detail
        product_finish_option/   child: finish/upgrade option + price
        property_unit/           minimal unit record (full status machine = Phase 1)
        gallery_tag/             free tags master
        gallery_item/            photo/render/drone/video/360/plan… with rights, consent, status
        gallery_item_tag/        child (Table MultiSelect) → Gallery Tag
        gallery_rendition/       child: generated crops 1:1, 4:5, 9:16, 16:9 + watermark
        gallery_usage/           where each item was used (channel, doc, date)
        gallery_collection/      saved sets ("YOLO launch kit")
        gallery_collection_item/ child
        gallery_import/          ZIP bulk import job
        shoot_request/           ask photographer/site team for missing media
    services/
      pricing.py                 price-from / counts roll-up (units → product → project)
      media.py                   image processing: size, orientation, EXIF/GPS, crops, watermark, dHash
      picker.py                  channel-aware media picker + usage warnings
      ai_tagging.py              optional vision tag suggestions (human confirms)
    api.py                       whitelisted endpoints (picker, record usage, project summary)
    demo.py                      `bench execute prime_estate.demo.setup`
    templates/                   public project pages
    www/projects/                /projects list page
    fixtures/                    roles, workspace
  docs/
  .github/workflows/ci.yml
```

## 2. Requirement → ERPNext mapping (Phase 0)

| Requirement (3A) | Decision | Notes |
|---|---|---|
| Project identity, company, status, dates | **New** `Development Project` + link to ERPNext `Project` (optional) and `Company` | Keeps ERPNext Project for costing/tasks; our DocType holds the sales catalogue. 1:1 link enforced. |
| Brand | Data field now → link to `Creative Brand` in Phase 3b | Avoid creating Creative Hub DocTypes early. |
| Location, distances | New fields + child `Project Distance` | GPS as lat/lng floats + optional GeoJSON polygon (Phase 6 land map reuses). |
| Approvals / BOI / UDA | Data/Select summary fields now | Real links to `Statutory Approval` arrive in Phase 6. |
| Price-from (computed) | **New** roll-up service | Read-only; recomputed from `Property Unit` on every unit change. |
| Amenities | **New** `Amenity` master + child `Project Amenity` | |
| Selling points, FAQs, videos | New child tables | |
| Brochure, price sheet, floor plan book | Attach fields | |
| Website & SEO | `WebsiteGenerator` on Development Project | Route `/projects/<slug>`, only Approved + Website-rights media shown. |
| Products (Studio, 1BR…) | **New** `Project Product` | Replaces the generic `Unit Type`; also used as Item-like catalogue entry. ERPNext `Item` not used for units (units aren't stock). |
| Live stock per product | **New** minimal `Property Unit` | Phase 1 adds status machine, holds, pricing engine, accounting dimension. |
| Gallery media | **New** `Gallery Item` on Frappe `File` | Private files by default; renditions generated in background. |
| Tags | `Gallery Tag` + Table MultiSelect | Structured tags (room, time of day, amenity) are separate fields for filtering. |
| Rights, consent, artist's impression | Fields + validation | Picker enforces; disclaimer added in public page + picker payload. |
| Approval of media | Status field + role check | Only `Estate Catalogue Manager` can set Approved/Archived. |
| Crops, EXIF strip, GPS, watermark, duplicates | `services/media.py` (Pillow + numpy) via `frappe.enqueue` | dHash perceptual hash + Hamming distance threshold. |
| AI auto-tagging | `services/ai_tagging.py` | Off unless an API key is configured; writes *suggestions* only. |
| Bulk upload | Desk multi-upload + `Gallery Import` (ZIP) | Google Drive import and site-engineer mobile upload are wired in Phase 5 (Site Daily Log) — documented as deferred. |
| Collections, usage tracking, shoot requests | New DocTypes | Usage feeds the "used 3× in 30 days" warning. |
| Access | Roles `Estate Catalogue Manager`, `Creative` (+ System Manager) | Creative: read catalogue, create/upload media, cannot approve or edit project facts. |

## 3. ERD (Phase 0)

```mermaid
erDiagram
    COMPANY ||--o{ DEVELOPMENT_PROJECT : owns
    ERP_PROJECT ||--o| DEVELOPMENT_PROJECT : "1:1 costing link"
    DEVELOPMENT_PROJECT ||--o{ PROJECT_DISTANCE : has
    DEVELOPMENT_PROJECT ||--o{ PROJECT_AMENITY : has
    AMENITY ||--o{ PROJECT_AMENITY : referenced_by
    DEVELOPMENT_PROJECT ||--o{ PROJECT_SELLING_POINT : has
    DEVELOPMENT_PROJECT ||--o{ PROJECT_FAQ : has
    DEVELOPMENT_PROJECT ||--o{ PROJECT_VIDEO : has
    DEVELOPMENT_PROJECT ||--o{ PROJECT_PRODUCT : sells
    PROJECT_PRODUCT ||--o{ PRODUCT_SPECIFICATION : has
    PROJECT_PRODUCT ||--o{ PRODUCT_FINISH_OPTION : has
    PROJECT_PRODUCT ||--o{ PROPERTY_UNIT : "stock of"
    DEVELOPMENT_PROJECT ||--o{ PROPERTY_UNIT : contains
    DEVELOPMENT_PROJECT ||--o{ GALLERY_ITEM : media
    PROJECT_PRODUCT |o--o{ GALLERY_ITEM : "optional tag"
    PROPERTY_UNIT |o--o{ GALLERY_ITEM : "optional tag"
    AMENITY |o--o{ GALLERY_ITEM : "optional tag"
    GALLERY_ITEM ||--o{ GALLERY_ITEM_TAG : tagged
    GALLERY_TAG ||--o{ GALLERY_ITEM_TAG : used_in
    GALLERY_ITEM ||--o{ GALLERY_RENDITION : crops
    GALLERY_ITEM ||--o{ GALLERY_USAGE : "used in"
    GALLERY_ITEM |o--o| GALLERY_ITEM : duplicate_of
    GALLERY_COLLECTION ||--o{ GALLERY_COLLECTION_ITEM : contains
    GALLERY_ITEM ||--o{ GALLERY_COLLECTION_ITEM : in
    DEVELOPMENT_PROJECT ||--o{ GALLERY_IMPORT : bulk
    DEVELOPMENT_PROJECT ||--o{ SHOOT_REQUEST : needs
```

## 4. Hooks & jobs

| Hook | Purpose |
|---|---|
| `Property Unit` → `on_update`, `on_trash`, `after_rename` | Recompute product + project price-from, price-to, unit counts |
| `Project Product` → `on_trash` | Recompute project roll-up |
| `Gallery Item` → `after_insert`, `on_update` (file changed) | Enqueue `media.process_gallery_item` (long queue) |
| `Gallery Import` → `on_submit` | Enqueue ZIP extraction |
| Scheduler `daily` | Flag Gallery Items whose usage rights expired (`rights_expired = 1`), notify catalogue managers |
| Website | `Development Project` WebsiteGenerator; `/projects` list in `www/projects` |

## 5. Risks

- **Frappe v16 is very new** (Python 3.14, Node 24). Third-party apps may lag; Phase 0 only depends on frappe + erpnext.
- **Media storage growth**: renditions ×4–5 per image. Mitigation: renditions are JPEG/WebP ~85 quality, S3 offload planned for production (`frappe_s3_attachment` or object storage).
- **Smart crop quality**: Phase 0 uses an edge-energy centre-of-interest; may cut subjects on unusual renders. Mitigation: manual crop override per rendition (Phase 3b picker).
- **Consent data is personal data** (PDPA from 1 Jan 2027): consent docs stored as private files; access limited to catalogue managers.
- **Price-from correctness** depends on Phase 1 unit status rules; Phase 0 treats only `Available` units as sellable.

## 6. 3D explorer (added to Phase 0)

Every project gets a live 3D model that clients open from the project page (`#explore`) or full screen at
`/explore/<project-slug>`. Staff open it from the **View → 3D Explorer** button on the project form.

- **Model**: generated from the project's `Property Unit` records, so no 3D file is needed to start.
  Apartments become towers (building → floor → unit, widths proportional to area), land becomes plots,
  housing and villas become houses on plots.
- **Live availability**: units are coloured Available / Reserved / Sold. The page polls
  `prime_estate.api.explorer_status` every 15 seconds, so a status or price change in the ERP shows for
  clients without a reload.
- **Unit panel**: price (Available units only), tower, floor, size, bedrooms, facing, interior ideas from
  the Project Gallery (website-approved media for that product), similar available units, an Enquire
  button (WhatsApp when `sales_whatsapp` is set) and a shareable link (`?unit=<code>`).
- **Filters**: home type, available only, floor. A **Grid** view (stacking chart) is keyboard accessible
  and is the automatic fallback when WebGL is unavailable.
- **Public data only** (`services/explorer.py`): internal statuses are folded (Held → Reserved, Blocked →
  Not released), prices are sent only for Available units, and unpublished projects are hidden from guests.
- **Settings** on Development Project → Website: `Show 3D explorer`, `Sales WhatsApp number`.
- **Vendor**: `public/js/vendor/three.bundle.min.js` is three.js r187 (MIT) with OrbitControls,
  tree-shaken with esbuild from an entry file that re-exports the classes `explorer.js` uses.

Later phases replace the generated massing with the architect's model (GLB/IFC, mesh ↔ unit mapping),
add the 3D floor-plan walkthrough (`floorplan_engine`, Phase 3), and switch polling to realtime
events once holds exist (Phase 1–2).

### Cinematic rendering

The explorer renders like a film shot rather than a diagram:

- **Lighting**: Day, Dusk (default) and Night presets drive a gradient sky with a sun, image-based
  reflections from that sky, soft sun shadows and distance haze.
- **Buildings**: glass curtain-wall units with floor slabs, balconies and rails, warm lit windows, a
  glowing lobby, a gold roof crown, a sky garden and a pool. Villas have lit windows and hip roofs.
- **Availability**: each unit carries a glowing light strip (green, amber or dark). "Colour by status"
  tints the whole glass for a quick read. The selected unit gets a gold halo.
- **Site**: plaza, lawns, water, trees, street lamps, roads and a city skyline fading into the haze.
- **Film pipeline**: HDR render → bloom → ACES tone mapping → vignette and light grain.
- **Intro**: a letterboxed fly-in with the project title. It is skipped for deep links (`?unit=`), on any
  touch or scroll, and when the device asks for reduced motion.
- **Low-power phones** render without shadows and at a lower pixel ratio.

The geometry is still generated from unit records. Uploading the architect's model, floor plans and
sizes replaces the generated massing unit by unit; the lighting, film pipeline and live availability
stay the same.

### 3D floor plan per unit

Clicking an **available** unit opens its floor plan as a 3D model (walls, doors, windows, furniture, room
names and sizes) while the panel keeps showing status, price and details. The bar lists the other
available units of the same type so a client can hop between them; "Back to building" returns to the
project view. Reserved and sold units get a "View 3D floor plan" button instead.

The plan comes from the product's **Floor Plan Model** JSON (`services/floorplan.py` documents the
format: rooms, doors, windows in metres). Until a real plan is entered the system draws an indicative
layout from bedrooms, bathrooms and area, and labels it "Indicative layout · final plan to follow".
Plots have no floor plan.

### Furnished interiors and walking inside

The 3D floor plan is furnished per room type (sofa with cushions, rugs, TV, dining set, beds with
bedside lamps, kitchen with island and stools, bathroom fittings, balcony seating, plants, wall art),
with plank and tile floor textures and warm lamp light. Accent colours vary by home type.

Moving around:
- **Dollhouse**: drag to rotate, click a room (or its shortcut) to zoom in on it.
- **Walk inside**: full-height walls, ceilings and a daytime sky outside. Move the cursor towards an edge
  to look that way, click the floor to walk there, scroll or use the arrow keys to step, drag for a
  direct look. Room shortcuts walk to a standing point in each room and face into it.
- **Auto tour**: glides room to room, turning slowly; any click stops it.
- "Price & details" reopens the panel, which hides itself while walking.
