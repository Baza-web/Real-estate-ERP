# Prime Estate

`prime_estate` is a custom [Frappe](https://frappeframework.com) app for **Prime Estate**, a
Sri Lankan real-estate developer selling land plots, houses and condominium apartments on
instalment plans to local, diaspora and foreign buyers. It runs on **Frappe v16 + ERPNext v16**
and extends ERPNext rather than modifying it — every DocType, Custom Field, Workflow, Print
Format, Report and Workspace lives inside this app.

The repository root **is** the app (`bench get-app` / `bench new-app` layout) — there is no
separate `apps/` wrapper committed here.

## Where the project stands

See `docs/BUILD_PROMPT.md` for the full multi-phase specification and `docs/PHASE0_PLAN.md`
for what Phase 0 actually built, including every deliberate scope deviation from the full
spec (things reserved for Phase 1+).

Phase 0 ships:

- **Project catalogue**: `Development Project`, `Project Product`, `Property Unit`, `Amenity`.
- **Project Gallery**: `Gallery Item` with crops, EXIF handling, perceptual-hash duplicate
  detection, rights/consent tracking, collections, and a channel-aware `picker` service.
- **Public website**: project listing + project detail pages (black/gold), and a `/explore/<slug>`
  3D/2D Unit Explorer (procedural geometry — see Phase 0 plan for why).
- **Services** (`prime_estate/services/`): `unit_status`, `structure`, `pricing`, `explorer`,
  `floorplan`, `media`, `picker` — in the deliberately narrow form Phase 0 needs; later phases
  extend these, they do not replace the call sites.

Everything generated — building massing, floor plans, AI tag suggestions — is explicitly
**placeholder/stylised** and is called out as such in the code and in `PHASE0_PLAN.md`. No
Sri Lankan tax, legal or payroll value exists yet (that is Phase 1's Sri Lanka module); none
of the figures anywhere in this app should be treated as verified.

## Local development

This app targets Frappe v16 / ERPNext v16 (Python 3.14, Node 18+, MariaDB 10.6+, Redis).

```bash
bench get-app https://github.com/Baza-web/Real-estate-ERP --branch <branch>
bench new-site prime-estate.local --install-app erpnext --install-app prime_estate
bench --site prime-estate.local execute prime_estate.demo.setup
bench --site prime-estate.local run-tests --app prime_estate
```

Demo users (created by `prime_estate.demo.setup`) are documented in that module's docstring.

## Conventions

- Unit status changes only go through `prime_estate.services.unit_status.transition()` —
  never write `Property Unit.status` directly.
- Public/guest-facing code must only ever return data through
  `prime_estate.services.explorer.public_unit()` (or an equally narrow, explicitly public
  function) — never serialize a full `Property Unit`/`Development Project` doc to a guest.
- Money fields use Frappe `Currency`/`flt` with explicit precision; see `PHASE0_PLAN.md` for
  what is and isn't implemented yet (the full pricing engine is Phase 2).
