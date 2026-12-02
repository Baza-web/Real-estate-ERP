# Prime Estate — Real Estate Developer ERP

A Frappe app on top of **ERPNext v16** for a Sri Lankan developer selling land plots, houses and
condominium apartments on instalment plans, to local, diaspora and foreign buyers.

The full specification is in [`docs/BUILD_PROMPT.md`](docs/BUILD_PROMPT.md). The work is built in
phases; each phase lands on its own branch and is merged after review.

| Phase | Scope | Status |
|---|---|---|
| **0** | Projects, Products & Project Gallery | ✅ built — see [`docs/PHASE0_PLAN.md`](docs/PHASE0_PLAN.md) |
| 1 | Foundation: Sri Lanka regional setup, units, status machine, audit | next |
| 2 | Sell: pricing engine, holds, CRM, booking, contracts, collections, portal | |
| 3 | 3D Unit Explorer + `floorplan_engine` | |
| 3b / 3c | Creative Hub + Creative AI skills | |
| 4 – 7 | Revenue & finance, construction, land & legal, HR, handover, differentiators, AI | |

## Phase 0 — what's in it

**Estate Catalogue** module:

- **Development Project** — the project profile (identity, status, EN/SI/TA descriptions, location and
  distances, facts and approvals, amenities, USPs, FAQs, videos, documents) and its **public web page**
  at `/projects/<name>`, plus a `/projects` listing.
- **Project Product** — what each project sells: Studio, 1BR, 2BR, Penthouse, Plot – 10 perch, Villa Type A…
  with layout, size ranges, specifications, finish/upgrade options, floor plans, 3D/360 links and
  marketing copy.
- **Property Unit** (minimal) — every unit belongs to one product. Price-from, price-to and
  "12 of 40 available" are **calculated live** from Available units; nobody types them.
- **Gallery Item** — photos, renders, drone, site progress, video, 360, floor plans… tagged by project,
  product, unit, amenity, room, time of day and free tags, with usage rights per channel, rights expiry,
  artist's-impression flag and people/consent tracking. Only an **Estate Catalogue Manager** can approve.
- **Automatic processing** on upload: size/orientation, EXIF capture time + GPS (kept internally, stripped
  from every rendition), smart crops **1:1, 4:5, 9:16, 16:9**, web + thumbnail, optional watermark,
  perceptual-hash **duplicate detection**, low-resolution flag for Ads, optional AI tag *suggestions*.
- **Media picker** (`prime_estate.api.get_pickable_media`) — returns only media that is approved,
  licensed for the channel, not expired and consented; adds the disclaimer for artist's impressions and
  warns when an image was used too often recently.
- **Gallery Usage**, **Gallery Collection**, **Gallery Import** (ZIP bulk upload), **Shoot Request**.
- **3D explorer**: a live 3D model of every project, built from its units and coloured by availability.
  Clients tap a unit for price, details and interior ideas; changes in the ERP appear within seconds.
  Open it on the project page or at `/explore/<project-slug>`.
- Roles: **Estate Catalogue Manager**, **Creative**.

## Design system

The public site uses the **Prime Estate** design system generated with the
[ui-ux-pro-max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) skill (MIT, installed in
`.claude/skills/ui-ux-pro-max` so Claude Code applies it on this repo):

- `design-system/prime-estate/MASTER.md`: rules, tokens and project decisions (premium black and gold,
  Cormorant Garamond with Montserrat, frosted glass, inline Lucide icons, reduced-motion support)
- `design-system/prime-estate/preview.html`: the skill's visual preview of the system
- `prime_estate/public/css/estate.css` and `public/js/estate.js`: the implementation. It uses no
  framework, fonts are self-hosted, and it does not depend on GSAP.

## Development setup

Requirements (Frappe v16): Python 3.14, Node 24, MariaDB 10.6+ (11.x recommended), Redis, yarn.

```bash
bench init --frappe-branch version-16 frappe-bench && cd frappe-bench
bench get-app --branch version-16 https://github.com/frappe/erpnext
bench get-app https://github.com/Baza-web/Real-estate-ERP
bench new-site dev.localhost --install-app erpnext --install-app prime_estate
bench --site dev.localhost set-config developer_mode 1
bench --site dev.localhost execute prime_estate.demo.setup   # demo projects, products, units, gallery
bench start
```

Open `http://dev.localhost:8000/app/estate-catalogue` (Desk) and `http://dev.localhost:8000/projects`
(public pages). Demo users are printed by the demo script.

### Tests

```bash
bench --site dev.localhost set-config allow_tests true
bench --site dev.localhost run-tests --app prime_estate
```

## Credits

- Floor-plan logic in later phases is adapted from
  [facebookresearch/House3D](https://github.com/facebookresearch/House3D) (Apache-2.0).
- Creative skills in Phase 3c are adapted from
  [charlie947/social-media-skills](https://github.com/charlie947/social-media-skills) (MIT).

Proprietary — © BAZA Group.

## Phase 1 — Foundation

Buildings and floors, a guarded unit status machine with atomic holds and an insert-only audit trail, Sri Lanka settings (dated tax and payroll rates, foreign ownership rules, districts), accounting dimensions per unit and building, and a 4-second live explorer. See `docs/PHASE1_PLAN.md`.

After creating your company: `bench --site <site> execute prime_estate.sri_lanka.accounts.setup_company --args "['<Company>']"`.

All seeded Sri Lankan rates are unverified starting values. Have an adviser confirm them before use.

## Continuing the build

`docs/MASTER_PROMPT.md` is the single prompt for all remaining phases. Paste it into Claude Code and add "Build Phase N."
