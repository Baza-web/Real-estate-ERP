# Master prompt: Prime Estate ERP (all in one)

> One prompt for the whole project. It replaces `BUILD_PROMPT.md` and `PHASE1_PROMPT.md` as the thing you paste.
> Open Claude Code in this repository (`Baza-web/Real-estate-ERP`), paste everything below the line, and add one sentence at the end: **"Build Phase N."**
> Before each phase: review and merge the previous phase's pull request.

---

## A. Role and goal

You are a senior Frappe/ERPNext architect continuing **Prime Estate**: a custom Frappe app (`prime_estate`, the repository root is the app) on **ERPNext v16** for a large Sri Lankan real estate developer in the style of Prime Lands. The company sells **land plots, houses and condominium apartments** on **instalment plans** to local, diaspora and foreign buyers.

Lifecycle to cover end to end:
**Land acquired → approvals → project built → units priced and sold → instalments collected → revenue recognised → deed / handover → after-sales and condominium management.**

Three things must stand out: a **cinematic 3D explorer** tied to live unit availability, a **Creative Hub** that turns project media into content, and **Sri Lankan compliance** kept as dated configuration.

## B. Read first, in this order

1. `README.md`, `docs/PHASE0_PLAN.md`, `docs/PHASE1_PLAN.md`: what exists and why.
2. `design-system/prime-estate/MASTER.md`: visual rules for every client-facing screen. Use the `ui-ux-pro-max` skill in `.claude/skills/` for new screens.
3. The code: `prime_estate/services/` (`unit_status`, `structure`, `pricing`, `explorer`, `floorplan`, `media`, `picker`), `prime_estate/sri_lanka/`, `prime_estate/api/`, `prime_estate/tests/`.
4. The ERPNext source for whatever you are about to extend (see rule 3).

## C. Where the project stands

| Phase | State | What it delivered |
|---|---|---|
| 0 Catalogue | Done (PR #1) | Development Project, Project Product (Studio, 1BR, 2BR, plots, houses), Property Unit, amenities, Project Gallery (crops, EXIF strip, duplicates, rights and consent, collections, usage, channel-aware picker), public project pages in black and gold, 3D explorer (`/explore/<slug>`): generated towers, plots and villas, day/dusk/night, unit panel, furnished 3D floor plans, walk-through with cursor steering and auto tour |
| 1 Foundation | Done (PR #2) | Building and Floor records, guarded unit status machine, atomic holds with expiry, insert-only Unit Status Log, 4-second live explorer, Sri Lanka module (dated tax and payroll settings, stamp duty, APIT, foreign ownership rules, districts), developer accounts, accounting dimensions for Property Unit and Building, 46 tests |
| 2 onward | To build | See Section E |

Things that are placeholders today and must stay honest:

- Buildings and interiors are **generated and stylised**. Real architect models, floor plans and sizes will be supplied; build import paths, never fake precision.
- Every Sri Lankan rate and legal rule is an **unverified starting value**. Never mark one Verified yourself.
- Reserve, book and later status moves have no sales documents behind them yet.
- Admin screens are stock ERPNext forms.

## D. Rules (they apply to every phase)

1. **Never modify ERPNext or Frappe core.** Everything lives in `prime_estate`: DocTypes, Custom Fields and Property Setters as fixtures, `hooks.py`, Workflows, Print Formats, Reports, Workspaces, pages.
2. **Reuse ERPNext before building.** Accounting, tax, AR/AP, payments, bank reconciliation, budgets, purchasing, stock, projects, assets and HR/payroll exist. Extend them.
3. **Read the real source before extending it**: at least `payment_schedule`, `payment_terms_template`, `sales_invoice`, `payment_entry`, `payment_request`, `dunning`, `accounting_dimension`, `budget`, `process_deferred_accounting`, `projects/`, `buying/`, `stock/`.
4. **Verify every extra Frappe app** (hrms, payments, crm, insights, helpdesk, a WhatsApp app) works on v16 before adding it. If not, say so and propose an alternative.
5. **Rates and legal rules are dated configuration** (`effective_from`), read through `sri_lanka/rates.py`. Nothing hard-coded.
6. **Unit status changes only through `services/unit_status.transition()`.** New steps (booking, contract, cancellation) call it with `reference_doctype` and `reference_name`. Never write `status` directly.
7. **Money is exact.** Use Frappe currency fields and `flt` with precision; every posting goes through standard ERPNext documents so the ledger stays consistent; every posting carries the Property Unit and Building dimensions.
8. **Public endpoints expose only public fields.** Reuse `services/explorer.public_unit`; never leak customer names, prices marked hidden, or internal notes. Rate-limit guest endpoints.
9. **Personal data**: store the minimum, restrict by role, log access to NIC/passport files, follow Sri Lanka's Personal Data Protection Act.
10. **One phase at a time.** Do not start the next phase or build ahead.

**How to work in each phase**

1. Start with a short plan in `docs/PHASE<N>_PLAN.md`: DocTypes and ERD, what is ERPNext standard / extended / new, hooks and jobs, patches for existing data, risks. Then build without waiting, unless a decision cannot be undone.
2. Branch `phase-<N>` from the merged default branch. Small commits.
3. Write tests with the code (`IntegrationTestCase`). Every rule in the phase's acceptance list gets a test.
4. Before finishing: `ruff check`, `ruff format`, `bench migrate`, `bench --site <site> execute prime_estate.demo.setup`, `bench --site <site> run-tests --app prime_estate`, and open the changed screens in a real browser.
5. Open a pull request. Report plainly: what was built, what was verified, what was **not** verified, and every deviation from this prompt.

**Lessons already learned on this codebase (do not rediscover them)**

- Frappe v16 rejects string SQL functions in `get_all` fields; use the dict form, e.g. `{"COUNT": "*", "as": "n"}`.
- Guest-visible DocTypes need `allow_guest_to_view`; website routes come from `WebsiteGenerator`.
- `frappe.cache.lock(frappe.cache.make_key(...))` plus `get_value(..., for_update=True)` is the locking pattern in use.
- Deleting documents queues one background job each; a site with no worker fills its queue (`bench purge-jobs`).
- Never `frappe.db.commit()` inside code that tests call; guard with `frappe.flags.in_test` or use savepoints.
- A bare test site has not run the setup wizard: create masters such as Warehouse Type yourself in tests.
- three.js is bundled with esbuild into `public/js/vendor/three.bundle.min.js`; there is no CDN and no `.min` build to download. Fonts are self-hosted.
- The explorer must keep working without WebGL (grid fallback) and with reduced motion.
- Anonymous visitors get version polling; realtime push is for signed-in staff only.

## E. Phases

Phases 0 and 1 are done. Build the rest in this order. Section numbers refer to the specification in Part F.

**Phase 2 — Sell.** Pricing engine and approval workflows (4.3); price lists per project, floor-rise and view premiums, discounts with approval limits. CRM sources and lead routing, site visits. **Reservation → Booking → Sale Contract** (4.4), each driving the status machine. Payment plan templates built on ERPNext Payment Terms; schedules, demand invoices, receipts, allocation, reminders and late interest via Dunning. Foreign and diaspora checks at booking (4.5) using `rates.foreign_buyer_check`. Payment gateways through the `payments` app. Customer portal v1 (`/portal`): my unit, schedule, statements, pay, documents. Sales Console for agents (hold, reserve, quote) using the Phase 1 API. Replace generated geometry with real plans: **Plan Mapper** to trace units on uploaded floor plans, and the 2D floor-plan viewer.
*Accept when:* a lead becomes a booked unit with a contract, schedule, invoice and receipt in a browser; price approvals and discount limits are enforced; cancelling a booking reverses cleanly and reopens the unit; a foreign buyer is stopped or warned as configured; the portal shows only the signed-in buyer's data.

**Phase 3 — Explorer with real models.** GLB/glTF import per building (Draco), masterplan map (MapLibre, plot GeoJSON), Floor Plan Model from real plans, `floorplan_engine` (5.1): walk grid with collision, path to room, guided tour, room areas, auto-furnish. Unit sheet PDF and instalment calculator. Embeddable public widget and deep links (`?unit=`).
*Accept when:* an uploaded model and plan replace the generated ones with no code change; walking respects walls; it runs at a usable frame rate on a mid-range phone.

**Phase 3b — Creative Hub (6A).** Brands, encrypted social accounts, posts, calendar, approvals, scheduled publishing, comments, templates, blog → WordPress, Voice Studio, team chat, all fed by the Project Gallery picker. Real estate extensions: event-driven drafts (new launch, price change, milestone, sold-out), auto-creatives from the 3D engine, explorer deep links with attribution, Meta ad-creative drafts.

**Phase 3c — Creative AI skills (6B).** Creative Skill engine and Brand Voice first; then Content Matrix, Hooks, Caption builder, Post Score, carousels, Reel script → 3D walkthrough video, Creative Analytics funnel, Trend radar, diaspora newsletter. No post goes out without human approval.

**Phase 4 — Revenue and finance.** Revenue contracts and the monthly Revenue Run under IFRS 15 / SLFRS 15 (4.6), cancellation and transfer accounting, commissions (4.8), bank statement mappings, finance dashboards.
*Accept when:* the revenue run is reproducible, reversible and reconciles to the ledger by unit and building.

**Phase 5 — Build.** BOQ, cost codes, commitments, variations, progress claims and retention, stores per site, construction milestones that trigger demand invoices, site logs with photos (4.7).

**Phase 6 — Land, legal, people, after-sales.** Land acquisition and title, UDA and CMA approval tracking, deeds and stamp duty, HR and payroll with EPF/ETF/APIT through `hrms`, handover and snags, condominium management, broker portal (`/partners`).

**Phase 6b — Differentiators, wave 1 (6C).** Digital Sales Room, WhatsApp Flows and catalogue, home-loan module, diaspora remote-purchase workflow, referral rewards.

**Phase 6c — Differentiators, wave 2 (6C).** AI construction progress from 360/drone photos, Gaussian splat tours, pricing assistant and scenario simulator, owner app with rent/resale desk, Unit Digital Passport, next-best-action, market and cost intelligence, showroom/co-browse mode.

**Phase 7 — AI and polish.** NIC/passport/deed OCR prefill, instalment-default risk score, lead scoring, English/Sinhala/Tamil WhatsApp assistant with human handoff, cash-flow forecast; performance, security review, production deployment with `frappe_docker`, backups and restore drill.

**What the owner will supply (ask when a phase needs it):** real project list and unit schedules, architect floor plans and 3D models, price lists and payment plans, the chart of accounts, confirmed tax and legal values, gateway and WhatsApp credentials, brand assets and photos.

---

# Part F. Full specification

> Reference for all phases. Section 3A, 4.1 and 4.2 are already built; keep them as the contract the later phases rely on. Where this text and the code disagree, the code and the phase plan documents win; note the difference in your report.

## 1. Stack

| Layer | Choice |
|---|---|
| Framework | Frappe v16 + ERPNext v16 (MariaDB, Redis, RQ workers, Socket.IO) |
| Apps | `erpnext`, `hrms` (payroll/attendance), `payments` (gateway framework), `prime_estate` (ours). Optional after verification: `crm` (Frappe CRM UI for sales), `insights` (BI), `helpdesk` (after-sales tickets) |
| Back-office UI | Frappe Desk (lists, forms, reports, workspaces) + custom Desk pages for heavy screens |
| Rich UIs | Vue 3 + `frappe-ui` + Tailwind SPAs bundled inside `prime_estate` (Doppio-style): **Unit Explorer**, **Sales Console**, **Customer Portal** (served at `/portal`), **Broker Portal** (`/partners`) |
| 3D / plans | Three.js via TresJS (Vue) — GLB/glTF models (Draco), SVG 2D floor plans, MapLibre GL for site/land maps |
| Geometry | GeoJSON in JSON/Geolocation fields; area/overlap computed in Python with `shapely` + `pyproj` |
| PDFs | Frappe Print Formats (Jinja) → PDF; Sinhala/Tamil fonts embedded |
| Mobile | Customer & broker portals as installable PWAs; sales/site staff use the Frappe mobile-friendly SPA with offline queue for site-visit check-ins and progress photos |
| Infra | `frappe_docker` for local and production; AWS ap-south-1 or ap-southeast-1; nightly encrypted backups to S3 |
| Tests | `IntegrationTestCase` for server, Cypress/Playwright for SPAs |

---

## 2. How ERPNext is used (map, don't rebuild)

| Need | ERPNext building block | What `prime_estate` adds |
|---|---|---|
| Group & subsidiaries | Company (multi-company), inter-company JE | Company type (Land Co., Apartments PLC, Port City SPV) |
| Projects, buildings | **Project** (one per development) + Task | Building/Block, Floor, Phase DocTypes linked to Project |
| Unit tracking in accounts | **Accounting Dimension** | Add dimensions **Property Unit** and **Building** on all GL entries |
| Customers | Customer, Contact, Address | KYC fields (NIC/passport, nationality, residency, foreign flag, preferred currency/language) |
| Leads & pipeline | Lead, Opportunity (or Frappe CRM Lead/Deal) | Source/campaign/ad IDs, scoring, routing, site visits |
| Instalment plans | **Payment Terms Template** + Payment Schedule | Real-estate plan generator incl. construction-milestone terms |
| Demand notes | **Sales Invoice** per instalment/milestone | Auto-generated from schedule + milestones; custom print format |
| Receipts | **Payment Entry**, Payment Request (gateways), Payment Reconciliation | LankaPay/PayHere gateway controllers, PDC register |
| Reminders / late fees | **Dunning** + Dunning Type | Multi-channel reminders (WhatsApp/SMS/email), interest rules |
| Statements | Process Statement of Accounts | Branded customer statement |
| Taxes | Sales/Purchase Taxes & Charges Templates, Tax Category, Tax Withholding Category | Sri Lanka regional: VAT 18%, SSCL, WHT, stamp duty calc |
| Revenue recognition | Journal Entry (and `process_deferred_accounting` as reference) | **IFRS 15 / SLFRS 15 Revenue Run** (Section 4.6) |
| Construction budget | **Budget** + Cost Center + Project costing | BOQ, cost codes, commitments, progress claims, retention |
| Procurement & stores | Material Request, RFQ, Supplier Quotation, Purchase Order, Purchase Receipt, Purchase Invoice, Stock Entry, Warehouse (one per site) | Link to cost codes & BOQ lines |
| Subcontractors | Supplier + Purchase Order (service) | Progress Claim / certification / retention DocTypes |
| Bank | Bank Account, Bank Statement Import, Bank Reconciliation Tool | Sri Lankan bank CSV mappings |
| Fixed assets | Assets module | — |
| HR / payroll | HRMS: Employee, Attendance, Leave, Salary Structure, Payroll Entry | EPF/ETF/APIT salary components & reports (C-form style), commission payouts |
| BI | Insights / Query Reports / Number Cards / Dashboards | Real estate dashboards |

---

## 3A. Phase 0: Projects, Products & Project Gallery (build first)

The **project catalogue** is the single source of truth that sales, the Unit Explorer, the website/portal and the **Creative Hub** all read from. Build it before anything else so the team can start loading real projects and photos on day one.

**`Development Project`** (extends ERPNext `Project` via a 1:1 link, or Custom Fields on Project):
- **Identity:** name, slug, brand (links to Creative Brand), company, project type (Apartment / Land / Housing / Villa / Mixed / Commercial), status (Upcoming → Pre-launch → Launched → Under Construction → Completed → Sold Out), launch date, expected completion, tagline, short and long description (EN / SI / TA).
- **Location:** address, district, city, GPS pin, map polygon, distances to key places (Colombo, highway entrance, schools, hospitals, supermarkets) as a child table, and a "why this location" text.
- **Facts:** land extent, number of buildings/floors/units, approvals (links to Statutory Approval), BOI/UDA status, developer, architect, contractor.
- **Commercials:** price-from (computed from available units, never typed by hand), payment plans offered, bank partners for loans, foreign-buyer eligibility (yes/no + notes).
- **Amenities:** a child table from an `Amenity` master (pool, gym, rooftop BBQ, kids' play area, 24h security, EV charging…) with an icon, a description and optional photos.
- **Selling points:** 3–8 USPs, used by the Creative Hub and the website.
- **Documents:** brochure PDF, price sheet, floor plan book, specification sheet, FAQs (child table), video links (YouTube, drone, walkthrough), 360° tour links.
- **Website & SEO:** published flag, meta title and description, OG image, URL. Renders a public project page and the Explorer.

**`Project Product`** (the products sold in each project, e.g. **Studio, 1 Bedroom, 2 Bedroom, 3 Bedroom, Penthouse, Duplex, Land Plot – 10 perch, Villa Type A**):
- **Basics:** project, product name, code, category (Apartment / Plot / House / Commercial), bedrooms, bathrooms, balconies, maid's room, parking.
- **Size:** area ranges (carpet, internal, super, in sq ft; plot extent in perches), price-from and price-to (computed from its units), number of units, number available.
- **Design:** floor plan images, SVG plan, Floor Plan Model (from 5.1), GLB, 360° tour, specifications (flooring, kitchen, bathroom fittings, AC, finishes), and finish/upgrade options with prices.
- **Selling:** marketing description and highlights (EN / SI / TA), the ideal buyer ("first home", "investor", "diaspora retirement"), payment plan examples.
- **Links:** this **replaces/extends `Unit Type` from Section 3**. Every Property Unit links to exactly one Project Product, so each product shows live stock ("12 of 40 available").

**`Project Gallery`** (child of the project; media are Frappe `File` + a `Gallery Item` DocType):
- **Media types:** photo, render, drone shot, site progress photo, video, 360°, floor plan, amenity, location/neighbourhood, lifestyle, event (launch, handover), document image.
- **Tags:**
  - project
  - optionally a building, floor, **Project Product** or Property Unit
  - **Construction Milestone** (for progress photos)
  - amenity
  - room type (living, kitchen, bedroom…)
  - season/time (day, dusk, night)
  - orientation (portrait, landscape, square)
  - free tags
- **Rights & accuracy:**
  - **source**, e.g. Architect render, Own photographer, Site engineer, Drone vendor or Customer.
  - **usage rights**: Internal / Website / Social / Ads, plus an expiry date.
  - an **"artist's impression"** flag, which adds the disclaimer automatically wherever the image is used.
  - **people present** (yes/no) and a **model or customer consent** link. Images of people can't go to social or ads without consent.
- **Quality & approval:**
  - status: Uploaded → Approved for use → Archived.
  - a **hero** flag and sort order.
  - resolution checks, with low-resolution images blocked from ads.
- **Processing on upload (background job):**
  - generate web sizes and crops: 1:1, 4:5, 9:16 and 16:9, with smart cropping that keeps the subject.
  - watermark/logo variant per brand.
  - strip EXIF (keeping GPS internally for site photos).
  - perceptual-hash duplicate detection.
  - AI auto-tagging suggestions (room type, amenity, day/night), which **a human confirms**.
- **Bulk tools:** drag-and-drop multi-upload, Google Drive folder import, ZIP import, bulk tagging, and a mobile upload from the site engineer's phone (geo-tagged, auto-linked to today's Site Daily Log and the current milestone).
- **Search:** filter by project, product, tag, milestone, rights or date. Saved collections (e.g. "YOLO launch kit", "Penthouse hero shots").

**How the gallery feeds content** (connects to 6A / 6B):
- **Media picker:** the Social Post, Blog Post, Carousel builder, graphics templates and Reel studio all pick media **only from the Project Gallery**. Only Approved items whose usage rights cover that channel, aren't expired, and have consent where people appear can be picked.
- **Event-driven drafts:** these automatically pull the right media.
  - Milestone completed → that milestone's progress photos.
  - Launch → hero renders + amenities.
  - Product push → that product's floor plan, 3D still and interior renders.
- **Content Matrix:** ideas are generated **per project and per product** (e.g. "Studio at YOLO: 5 reasons investors pick it"), with suggested gallery items attached.
- **Repetition control:** each gallery item tracks where it has been used (post, channel, date, results). The picker warns "used 3× in the last 30 days" and suggests fresh items. Analytics show which images drive Explorer views and leads.
- **Asset requests:** if a post needs media the gallery lacks (e.g. no night shot of Tower B), the Creative can raise a **Shoot Request** task to the photographer/site team.
- **One source for every channel:** the website project page, Unit Explorer, customer portal, brochures and sales quote PDFs all read from the same gallery and product data. Update once and it shows everywhere.

**Access:**
- Creatives can view and upload gallery items and read project/product details and price-from.
- Only Project/Marketing Managers can approve gallery items and edit project facts.
- Cost and margin data are never shown here.

**Phase 0 demo data:**
- 3 projects (apartment, land, housing).
- Products such as Studio, 1BR, 2BR, 3BR, Penthouse, Plot 8/10/15 perch and House Type A/B.
- About 60 gallery items with tags, rights and consent examples. Use placeholder images.

**Phase 0 tests:**
- Price-from always equals the cheapest available unit.
- Products show correct live counts.
- The picker hides unapproved, expired, wrong-channel and no-consent items.
- An artist's-impression item always carries the disclaimer.
- Crops are generated.
- Duplicates are detected.

## 3. New DocTypes (`prime_estate`) — design all of these

**Land & legal (module: Land Bank)**
- `Land Parcel` — GeoJSON boundary, extent (perches/acres, auto from geometry), district, DS & GN division, zoning, status (Prospect → Due Diligence → Negotiation → Acquired → Subdivided → Sold Out), acquisition cost, valuation.
- `Title Deed` — deed no., notary, date, land registry, folio, title type (`Deed System` | `Bim Saviya`), chain-of-title child table (30 years), encumbrances.
- `Survey Plan` — plan no., licensed surveyor, date, file.
- `Statutory Approval` — authority (UDA, Local Authority, CEA, BOI, CMA, Port City Economic Commission, Fire, Water/Electricity), type, ref no., issue/expiry, status, documents; expiry alerts.
- `Due Diligence Checklist` (template + instance).

**Development (module: Development)**
- `Building` (Block/Tower), `Floor`, `Development Phase` — linked to Project.
- `Project Product` (defined in Section 3A; this replaces a separate Unit Type) — Studio/1BR/2BR/3BR/Penthouse/Plot/House types; areas; layout images; SVG plan; GLB model; 360° tour URL.
- **`Property Unit`** — code, project, building, floor, unit type, carpet / internal / super area (sq ft), plot extent (perches), frontage, facing, view tags (sea, lake, park, road, city), corner, parking, **status**, current list price, active price list, hold fields (held_by, hold_expiry, hold_reason), GeoJSON (plots), `svg_element_id`, `mesh_name` (3D), customer & sale contract links. Autoname from project/building/floor.

**Pricing (module: Pricing)**
- `Unit Price List` — versioned, effective from/to, workflow-approved, status.
- `Unit Price Rule` (child) — base rate/sq ft or /perch per unit type; floor rise per floor; view premium; corner premium; parking; phase escalation (e.g. +5% after X% sold); early-payment discount.
- `Unit Price Quote` — snapshot of every component, validity, discount with approval.

**Sales (module: Sales Contracts)**
- `Unit Hold` — unit, user/broker, customer, expiry; auto-expire job.
- `Site Visit` — lead/customer, project, scheduled/actual time, agent, GPS check-in, feedback.
- `Channel Partner` (extends Supplier or Sales Partner) — KYC, agreement, commission plan, attribution window.
- `Unit Booking` — booking form, KYC docs, booking fee (Payment Entry link), foreign-buyer checks.
- **`Sale Contract`** (submittable) — customer(s)/joint owners, unit, agreed price & breakdown, currency, payment plan, schedule child table, revenue method, agreement & deed status, cancellation/transfer links. On submit → sets unit `AGREEMENT_SIGNED`, creates Payment Schedule & Revenue Contract.
- `Payment Plan Template` — wraps Payment Terms Template with types: Down-payment + monthly, Date-based, **Construction-milestone-linked**, "1% monthly interest-free", Custom.
- `Unit Transfer`, `Contract Cancellation` (forfeiture rules, refund calc, approval workflow, reversal), `PDC Register`, `Buyer Bank Loan` (bank, sanction, disbursements).

**Revenue (module: Revenue)**
- `Revenue Contract` — per Sale Contract: method `Over Time` | `Point in Time`, legal basis note, transaction price, significant-financing flag & rate, capitalised commission.
- `Project Cost Estimate` — total estimated cost per building/phase (excl. land, uninstalled materials), revisions.
- `Revenue Run` (submittable, monthly) — computes % complete, revenue, cost of sales, contract asset/liability per contract; creates Journal Entries with Property Unit dimension.

**Construction (module: Construction)**
- `BOQ` + `BOQ Item` (Excel import), `Cost Code` (tree, WBS), link to Budget / Cost Center.
- `Commitment Register` view over POs/subcontracts per cost code.
- `Variation Order`, `Progress Claim` (contractor bill → certified value → retention %, sliding scale, advance recovery → creates Purchase Invoice), `Retention Release`.
- `Construction Milestone` — % complete, certified date, photos; **on completion triggers demand invoices** for linked plans.
- `Site Daily Log` — weather, labour, work done, geo-tagged photos.

**Handover & condo (module: Property Management)**
- `Handover Appointment`, `Handover Checklist`, `Snag` (pinned on floor plan coordinates, photos, contractor, status), `Defects Liability`.
- `Management Corporation`, `Condo Owner Register`, `Service Charge Plan` (generates monthly Sales Invoices), `Sinking Fund`, `Maintenance Ticket` (or Helpdesk), `Amenity Booking`.

**Sri Lanka regional (module: Sri Lanka)**
- `LK Tax Setting` (dated: VAT rate & registration threshold, SSCL rate & threshold, WHT rates, stamp duty slabs), `LK Payroll Setting` (EPF employee/employer %, ETF %, APIT tables), `Foreign Ownership Rule` (block freehold land to foreigners, require inward remittance proof for condos, BOI visa tiers), `FX Rate Source`.
- Fixtures: Sri Lankan chart of accounts template, tax templates, salary components (EPF 8/12, ETF 3, APIT), districts/DS divisions master data, VAT invoice print format.

**Integration & logs**
- `Lead Source Mapping`, `Meta Lead Ads Settings`, `WhatsApp Settings` & `WhatsApp Message Log`, `SMS Settings` (local provider), `Conversion Event Log` (Meta CAPI), `Gateway Settings` for LankaPay/PayHere (built as `payments` app gateway controllers).

---

## 4. Key logic (implement as server code + tests)

### 4.1 Unit status machine
`Available → Held → Reserved → Booked → Agreement Signed → Registered → Handed Over`, plus `Blocked` and `Cancelled → Available`.
- Transitions only via whitelisted service functions in `prime_estate/api/unit.py`, never by editing the field directly (field read-only; validate in `before_save`).
- Each transition writes a `Unit Status Log` and publishes `frappe.publish_realtime("unit_status", {...})`.

### 4.2 Atomic holds (no double-selling)
- In one DB transaction: `SELECT ... FOR UPDATE` on the unit row (`frappe.db.get_value(..., for_update=True)`), check status, set hold; plus a Redis lock key per unit as a fast guard.
- One active hold per unit; auto-expire via `scheduler_events["cron"]["*/5 * * * *"]`.
- **Test:** 50 concurrent hold requests → exactly 1 succeeds.

### 4.3 Pricing engine
`price = base_rate × area + floor_rise × (floor − start_floor) + view/corner/parking premiums + other charges − approved discounts`, from the active Unit Price List. Return full breakdown; bulk re-price with before/after preview; discount above thresholds goes through a Frappe **Workflow**.

### 4.4 Booking → contract → collections
1. Quote → Hold → Unit Booking (KYC, booking fee Payment Entry) → Sale Contract (approval workflow) → print agreement.
2. Schedule generated from the plan template. Date-based lines → scheduled job creates **Sales Invoices** X days before due. Milestone lines → when a `Construction Milestone` is completed, create invoices for every affected contract in a background job (`frappe.enqueue`, chunked).
3. Invoices credit a **Customer Advances / Contract Liability** account (not revenue); revenue comes only from the Revenue Run.
4. Receipts: Payment Entry allocated oldest-first; overpayment kept as advance; PDCs tracked to deposit/bounce.
5. Reminders T-7, T-1, due, +7, +30 via WhatsApp/SMS/email in the buyer's language, with a Payment Request link. Late interest through Dunning; waivers need approval.
6. Cancellation: forfeiture calc → approval → credit note / refund Payment Entry → reverse recognised revenue → unit back to Available. Transfer: move contract to new unit, carry receipts, regenerate schedule.

### 4.5 Foreign & diaspora rules
Block freehold land sale to foreign nationals (configurable); for foreign condo buyers require full payment by inward remittance before deed; capture remittance bank ref; multi-currency invoices with FX rate stored.

### 4.6 Revenue Run (IFRS 15 / SLFRS 15)
- Per contract: `Over Time` only if legal review confirms an enforceable right to payment; otherwise `Point in Time` at deed registration/handover.
- Monthly: % complete = cost incurred to date ÷ total estimated cost (per building/phase, from GL with Project/Building dimensions, excluding land & uninstalled materials). Revenue to date = % × transaction price; post the difference. Same for cost of sales.
- Significant financing component when payment and transfer differ by > 12 months.
- Output draft Journal Entries for review → submit. Reports: revenue waterfall, contract asset/liability, reconciliation to invoices & receipts.

### 4.7 Construction cost control
Report per project & cost code: **Original budget | Revisions | Current budget | Committed (open POs/subcontracts) | Actual (GL) | Forecast to complete | Variance**. Progress Claims create Purchase Invoices with retention withheld to a Retention Payable account.

### 4.8 Commissions
Rules by role/project/broker (flat, %, slab); triggers (booking, agreement, X% collected); clawback on cancellation; approval; payout via Additional Salary (staff) or Purchase Invoice (brokers).

---

## 5. Unit Explorer (2D + 3D) — key front-end

A Vue 3 + frappe-ui + TresJS SPA, used in four places: Desk page (`/app/unit-explorer`), Sales Console, Customer Portal, and a **public embeddable widget** (`/explore/<project>`, iframe-able on the company website).

Drill-down:
1. **Masterplan / land map** — MapLibre with plot/building polygons from GeoJSON; colour by status; hover tooltip; filters light up matches.
2. **3D building** — load the project GLB; meshes named per floor/unit mapped via `mesh_name`; orbit/zoom; floors coloured by availability; click a floor → it slides out ("exploded" view); sun-position toggle.
3. **2D floor plan** — SVG with each unit polygon linked by `svg_element_id`; colour by status.
4. **3D floor / unit** — extruded walls from the SVG or a per-Unit-Type GLB, furniture, first-person walk mode, measure tool; 360°/Matterport embed if available.
5. **Unit sheet** — layout, areas, view, facing, live price breakdown, **payment plan calculator** (LKR + buyer's currency), compare up to 3 units, WhatsApp share link, Hold / Reserve / Book site visit, brochure PDF.

**Plan Mapper** (Desk page for admins): upload masterplan image / floor-plan SVG or PDF / GLB; draw/snap polygons and link to units; list GLB mesh names and map to floors/units; validation that every unit is mapped once.

**3D pipeline and the House3D reference (https://github.com/facebookresearch/House3D)**
- Study House3D only as a **design reference**. Do **not** add it as a dependency. It is an archived (last commit 2020) C++/OpenGL research renderer for training AI agents, and it relies on the SUNCG dataset, which is no longer distributed. It cannot run in a browser.
- Borrow its ideas:
  - **Structured scene data:** a house is a JSON of levels → rooms (with a room type such as living, bedroom, kitchen, bath or balcony) → walls, doors, windows → objects with category labels.
  - **Auto-generated top-down semantic map:** each room coloured by type.
  - **First-person walk:** collision against walls, and "go to room" navigation.
- Build our equivalent as a `Floor Plan Model` DocType (JSON per Project Product). It stores levels, rooms with polygons and types, walls with thickness and height, openings (doors and windows) and furniture objects. From this one JSON, the app:
  - generates the 2D SVG plan with room labels and areas
  - extrudes the 3D floor/unit in Three.js, with walls, openings and floor materials
  - provides walk mode with wall collision and a "jump to room" menu
  - calculates room areas automatically and checks them against the unit's stated carpet area
- **Inputs, in order of preference:**
  1. The architect's **IFC** (Revit or ArchiCAD export), parsed with the open-source `web-ifc` / That Open Engine (`@thatopen/components`) or IfcOpenShell on the server, and converted into the Floor Plan Model plus a GLB.
  2. **DXF/SVG** floor plans traced in the Plan Mapper to build the JSON.
  3. A ready-made **GLB** from a 3D artist, with meshes named by convention (`B1_F07_U03`, `room_kitchen`).
- Furnished and empty toggle, a material/finish switcher (the buyer picks a tile or flooring option, which can feed an upgrade price), and day/night lighting.

Rules: live status via `frappe.realtime`; public mode shows only Available/Sold and list price (no discounts, holders, cost); Draco + lazy loading + LOD; 2D fallback when WebGL is unavailable; smooth on mid-range Android.

### 5.1 `floorplan_engine` (ported from House3D, Apache-2.0)
Create `prime_estate/floorplan_engine/` (Python) and `packages/floorplan-engine` (TypeScript, same algorithms, used in the browser). Port and adapt these parts of `House3D/house.py` and `House3D/metadata/` — keep the Apache-2.0 notice in each ported file and credit House3D in the README:

| House3D source | Our function | Used for |
|---|---|---|
| `genObstacleMap`, `genMovableMap` (doors treated as passable) | `build_walk_grid(plan, cell_cm=10)` | collision in first-person walk mode; mini-map with "you are here" dot |
| `setTargetRoom`, `_getRoomBounds`, `getDist` (BFS distance map) | `path_to_room(plan, start, room_type)` | "Jump to kitchen" / "Walk me to the balcony" buttons and an automatic guided tour (route through every room) |
| `_generate_room_type_map` + `colormap_*.csv` | `room_type_map(plan)` | colour-by-room 2D plans, brochure layouts, thumbnail generation |
| room polygons | `room_areas(plan)` | auto room areas; validate total vs the unit's stated carpet area (flag > 2% mismatch) |
| `ModelCategoryMapping.csv`, `room_target_object_map.csv` | `furniture_catalog` + `auto_furnish(plan)` | starting list of furniture categories and which room each belongs in; auto-furnish empty units (bed per bedroom, sofa in living) for renders |

Do **not** use House3D's C++ renderer, SUNCG model IDs or RL code (`roomnav.py`).
Tests: grid has no path through walls; every room reachable from the entrance; room areas within tolerance of hand-measured demo plans.

---

## 6. Other front-ends

- **Sales Console (SPA):** lead inbox with SLA timers, Kanban pipeline, site-visit calendar, one-click WhatsApp, quote builder using the Explorer, booking wizard, my commissions.
- **Customer Portal (`/portal`, PWA, OTP login for local & international numbers):** my units (with plan/3D view), payment schedule, pay now (Payment Request → gateway), receipts & statements, documents (agreement, approvals, deed copy), construction progress timeline with photos, snag reporting at handover, referrals, service-charge payments, language switch EN/SI/TA.
- **Broker Portal (`/partners`):** register with KYC, submit leads (duplicate & attribution-window check), see bookings and commission statements.
- **Desk:** workspaces per role (CEO, Sales, Collections, Finance, Projects, Legal, Stores, HR, Condo) with number cards and charts.

---

## 6A. Creative Hub (ported from our Gemflow / BazaWeb SaaS)

Port the Creative Hub from our existing repo **`Baza-web/BazaWeb`** (Next.js + Prisma). First read: `prisma/schema.prisma` (models `Brand`, `BrandSocialAccount`, `SocialPost`, `SocialPostComment`, `SocialPostTemplate`, `BlogPost`, `StaffGroup`, `GroupMessage`), `src/app/(app)/creative/**`, `src/lib/socialPublish.ts`, `src/lib/instagram.ts`, `facebook.ts`, `wordpress.ts`, `elevenlabs.ts`, `src/app/api/cron/publish-*`, and `canAccessCreativeHub` in `src/lib/rbac.ts`. Re-implement the same logic as Frappe DocTypes + a Vue SPA. Keep the rules exactly as they are; only add the real estate links listed below.

**Logic to keep (as it is in BazaWeb)**
- **Brand** = each subsidiary/project brand (e.g. Prime Lands, Prime Residencies, a Port City brand, or a flagship project like YOLO). Every brand gets a matching Project for creative tasks automatically.
- **Brand Social Account:** each brand has its own connection per platform (Instagram, Facebook, Pinterest, Telegram, Bluesky, WordPress). Access tokens are **encrypted at rest** and never returned in plaintext. The external account ID can be shown. Only the Owner can connect or disconnect (the `canManageIntegrations` rule).
- **Social Post:** belongs to a team (creative group) and a brand, with platform, title, caption, notes, images, scheduled time, and status **Idea → Drafting → Ready → Scheduled → Posted**. Assignees, creator, and a **content calendar** view.
- **Auto-publish with approval:**
  - A Creative can request auto-publish. An **Owner/Admin must approve** it before anything posts.
  - Editing an approved post that hasn't been published yet **clears the approval**.
  - A scheduled job (Frappe `scheduler_events`, every 5 minutes, in place of the `/api/cron/publish-*` routes) publishes approved, due posts per platform. Each platform keeps its own "published at" time and post ID.
  - Errors go to `publish_error` and the brand account's `last_error`, and the creator and approver are notified.
- **Post comments** (team discussion thread per post) and **Post templates** (reusable title, caption and platform presets, e.g. a weekly "New launch" post).
- **Blog Post:** title, HTML body, excerpt, featured image, status Draft → Scheduled → Published. Uses the same approval gate, then publishes to the brand's WordPress site and stores the WordPress post ID.
- **Voice Studio:**
  - ElevenLabs voice cloning and text-to-speech, with an optional sample pulled from YouTube.
  - **Speaker consent is mandatory** before cloning, audio files are checked to be real audio, and scripts are limited to 5,000 characters. Voice settings: stability, similarity and style.
  - Used here for project walkthrough voice-overs in English, Sinhala and Tamil.
- **Group chat** per creative team.
- **Access:** Owner/Admin see every creative team. Creatives see only their own team's hub.
  - In BazaWeb, Creatives never see prices. Keep that for cost, margin, discounts and the hold or owner names on units.
  - In this project, Creatives **may** see the public list price and Available/Sold status, because marketing needs them.

**Real estate extensions (new)**
- Every Social Post or Blog Post can link to a **Project, Building, Project Product or Property Unit**, and to a **Unit Explorer deep link** carrying UTM tags. Leads from that link are attributed back to the post, so the CRM can report bookings per post, campaign and creative.
- **Event-driven draft posts.** These are created as *Idea* status for a human to edit and approve, and never auto-published:
  - **Project launch:** carousel of renders + price-from + Explorer link.
  - **Construction milestone completed:** progress post with the milestone's site photos.
  - **Price list change or phase escalation:** "Prices increase on <date>" post.
  - **A building reaches 80% / 90% / 100% sold:** "Last few units" or "Sold out" post.
  - **Handover ceremony:** a post. Customer photos are used only with a consent flag on the Customer record.
- **Auto-creatives from the 3D/plan engine:**
  - Render a branded floor-plan image (from `room_type_map`), a 3D still and a short walk-through video. The video follows the `floorplan_engine` guided-tour path with a Voice Studio voice-over, and is output as square, 4:5 and 9:16 sizes.
  - All of these are attached to the draft post automatically.
- **Unit-of-the-week template:** picks an available unit (an agent chooses it, or it is the slowest-selling unit type), fills the caption from the unit's data, and goes through the normal approval.
- **Meta Ads link:** posts approved as ad creative can be sent to the Meta Ads MCP / Marketing API as an ad creative draft for the brand's ad account, still paused, for a human to launch.
- **Brand assets library:** logos, fonts, colour palette, approved render sets, and disclaimer text such as "Images are artist's impressions". This text is added to captions automatically.

**DocTypes:** `Creative Brand` (or extend ERPNext `Brand`), `Brand Social Account`, `Creative Team` (+ members), `Social Post` (+ child tables for images and per-platform publish results), `Social Post Comment`, `Social Post Template`, `Blog Post` (or reuse Frappe's Website `Blog Post` with extra fields), `Voice Profile`, `Voice Render`, `Creative Asset`, `Creative Automation Rule` (event → template → team).

**Tests:**
- Nothing publishes without approval.
- Editing a post clears its approval.
- Each brand's tokens are kept separate.
- Creatives can't read cost, discount or margin fields.
- An event creates exactly one draft post.
- Publish failures are logged, and the job retries without posting twice.

## 6B. Creative Hub upgrades from `charlie947/social-media-skills` (MIT)

Clone https://github.com/charlie947/social-media-skills and read every `skills/*/SKILL.md`. These are LinkedIn-first prompt workflows written for Claude and Codex. **Don't copy them in as they are.** Turn each useful one into a **Creative Skill**: a versioned prompt plus a structured-output schema, run server-side through the Claude API (model set in `Creative AI Settings`). Adapt each one to real estate and to Instagram, Facebook, TikTok, YouTube and WhatsApp. Keep the MIT notice and credit Charlie Hills in the README.

**New DocTypes**
- **`Creative Skill`:** name, source skill + commit, prompt template (Jinja), input fields, JSON output schema, model, version, active flag. This lets the team improve prompts without a deploy.
- **`Creative Skill Run`:** inputs, output, tokens/cost, user, linked post. This is the audit trail.
- **`Brand Voice`:** one per Brand. Holds the `about-me` and `voice` content.
- **`Content Pillar`:** 3–5 per Brand.
- **`Post Score`:** one per Social Post, per version.

**Global rule:** every AI output lands as an **Idea/Drafting** Social Post. The existing BazaWeb approval gate still applies, and AI never publishes.

| Source skill | Creative Hub upgrade | Real estate adaptation |
|---|---|---|
| `voice-builder` | **Brand Voice builder:** an interview wizard plus 3–5 sample posts produce `about` (audience, pillars, point of view, brand promise, **off-limits**) and `voice` (sentence length, rhythm, hook style, tone, signature phrases, **absence signals**, e.g. no em dashes) | One voice per brand: Prime Lands (trust/family), Port City (luxury/investor), YOLO (playful). Each voice gets EN, SI and TA variants. Every other skill reads the brand's voice first and refuses to claim a voice match if the voice isn't set up. |
| `content-matrix` | **Content Matrix generator:** pillars × 8 formats (Actionable, Motivational, Analytical, Contrarian, Observation, X vs Y, Present vs Future, Listicle) give 24–40 specific post ideas, which drop onto the calendar as Ideas | Example pillars: Location & lifestyle, Investment & ROI, Construction progress, Buying guide (legal/finance), Diaspora buying. Example ideas: "Apartment vs land in Gampaha: 10-year value", "5 deed checks before you buy". |
| `hook-generator` | **Hook generator** button on every post. It gives 6 angles (Number-led, Contrarian, Transformation, Authority, Admission, Future shock), max 40 + 40 characters. | Hooks may only use **facts from the ERP** (price-from, sq ft, distance to Colombo, % sold, milestone dates). A personal angle is used only when a real testimonial is attached. |
| `post-formatter` | **Caption builder:** a topic becomes a ready post using PAS, AIDA, BAB, STAR or SLAY, chosen from a dropdown | Adds the Unit Explorer deep link (UTM), a WhatsApp CTA, and the brand disclaimer ("artist's impression"). Character limits are set per platform. |
| `post-writer` | **Draft in brand voice** from a brief, a linked unit or project, or a construction milestone | Plugs into the event-driven drafts in 6A, which then become much better than template text. |
| `post-scorer` | **Post Score panel:** hook, voice match, value density, structure, publish readiness (each /10) plus 3 data-backed fixes | Scores against **our own top 10% posts**, using the Meta/IG Insights we pull for the brand, **plus bookings attributed via the Explorer link**. When there's no data it says "editorial only". Optional rule: approvers see the score, and a post scoring under X needs a second approver. |
| `analytics-dashboard` | **Creative Analytics** (Insights or Vue dashboard): engagement trend, follower growth, post performance scatter, day-of-week × hour heatmap, plus 5 written recommendations | Uses Meta Graph Insights instead of a LinkedIn export. It adds the funnel no social tool has: **post → Explorer views → leads → site visits → bookings (LKR)**. |
| `gemini-carousel` | **Carousel builder:** a design brief plus per-slide prompts, with an **approval gate before rendering** | Slides are filled from ERP data and the 3D engine (floor plan, 3D still, price-from, payment plan, location map). Render with our HTML→PNG pipeline. An image model (Gemini or another) is used only for background mood art and **never for the building itself**, so nothing is misrepresented. |
| `graphic-designer` | **HTML/CSS graphic templates** rendered to PNG (Playwright), with an image-model prompt as an alternative | Price cards, "only 5 units left", milestone badges and payment plan explainers, using Brand Assets (fonts, colours, logo). |
| `gemini-infographic` | **Infographic brief** | Buying-process explainers: booking → agreement → instalments → deed → handover, and foreign-buyer and diaspora steps. |
| `reels-scripting` | **Reel script studio:** analyse a reference Reel (hook, structure, language patterns), then write a script in the brand voice | The script drives the auto-generated **3D walkthrough video**, whose shot list comes from the floorplan_engine guided tour, plus a Voice Studio voice-over. Reference analysis only works from **uploaded files or links the team supplies**, with no scraping of other accounts. |
| `youtube-thumbnail` | **Thumbnail generator** | For project walkthrough and site-progress YouTube videos (the YouTube channel is a key channel for this market). |
| `quote-post` | **Quote/testimonial cards** | Only from **real** customer testimonials, stored with consent on the Customer record. Never invented. |
| `pinned-comment` | **First-comment helper** | A first comment with the Explorer link and WhatsApp number, toned down: this brand isn't deadpan or meme-style. |
| `niche-research` | **Trend & news radar:** dated stories from the last 7 days with sources | Property market, CBSL rates, tax changes, Port City news and competitor launches. It feeds the matrix. Only allowed web and search APIs are used. |
| `newsletter-voice` | **Diaspora newsletter** voice layer | A monthly email to diaspora leads and owners: new launches, progress and FX-friendly payment plans. |
| `profile-optimizer` | Skip for v1 (LinkedIn profiles). Optional later: **brand bio optimiser** for IG/FB/TikTok bios and highlights. | — |

**Guardrails, enforced in code, not only in the prompt**
- **ERP facts only:** prices, areas, dates and % sold are injected from the ERP at generation time and re-checked at approval. If the unit's price or status changed since drafting, the post is flagged "stale".
- **Disclaimer required:** posts must carry the brand disclaimer, and investment-return claims need Legal role approval (configurable keyword list: "guaranteed", "double your money"…).
- **No fake content:** no made-up testimonials, people or awards. Image generation is never used to depict the actual building, unit or site.
- **Cost controls:** every Creative Skill Run is logged with its cost, with a per-brand monthly AI budget cap.

**Tests:**
- Skills return valid JSON for the schema.
- A missing brand voice blocks voice-matched output.
- Facts in a draft equal the ERP values.
- A stale price is flagged.
- The budget cap stops runs.
- No AI path can set a post to Scheduled or Posted.

## 6C. Differentiators (market research Dec 2026 + product ideas)

Build these after the core works. Each one comes from what leading proptech platforms ship today or from the Sri Lankan market situation, adapted for our use.

**1. Personal "Digital Sales Room" per buyer** (replaces PDF quotes)
- Every quote becomes a private link showing: chosen units in the Explorer, price breakdown, payment plan calculator, project gallery, FAQs, agent photo plus WhatsApp, and a "Reserve now" button with payment link.
- **View analytics:** opened, time spent, which units or images viewed, and when they came back. Example alert to the agent: "Nimal reopened the 2BR quote 3× tonight, call now."
- The link expires when the price list changes, and the buyer is offered the updated quote.

**2. Showroom & remote sales mode**
- **Sales-gallery kiosk:** a touch-screen masterplan or 3D model, with the agent's iPad as remote control, plus an "email me this unit" QR code.
- **Live co-browse:** the agent and buyer view the Explorer together over a video call, so the agent guides a diaspora buyer in Melbourne through units. Book it from the portal in the buyer's time zone.

**3. Photoreal tours with Gaussian splatting**
- Capture show apartments, completed units, amenities and the site with phone video, a 360 camera or a drone, then process it into a 3D Gaussian Splat (`.spz` / `.ply` via a processing service or open-source tooling).
- Display it in the Explorer with a WebGL splat viewer (e.g. PlayCanvas or Spark for Three.js), with waypoints, floor-plan orientation and CTAs.
- Splats are used for **real, built spaces only**. Off-plan units still use 3D models with the "artist's impression" label.

**4. AI construction progress from 360 & drone**
- Monthly 360 walks per floor are pinned to floor-plan positions, plus a drone flight per tower. Captures are stored by date and location so the same view can be compared over time.
- A vision model (DroneDeploy-style, or our own vision-language model pipeline) suggests the percentage complete per trade and per floor, and flags gaps.
- A **site engineer confirms** before anything feeds:
  - construction milestones, and therefore demand invoices
  - **contractor progress-claim checks**, comparing the certified value against what is visibly built
  - the buyer portal: "watch your floor being built" timelapse
  - the Project Gallery, and from there the Creative Hub

**5. WhatsApp-first selling**
- **Click-to-WhatsApp ads** land in our inbox, tagged with the source ad.
- A **WhatsApp catalogue** lists projects and products.
- **WhatsApp Flows** (in-chat forms) handle qualifying questions (budget, bedrooms, buying for self, family or investment), booking a site visit with a map pin, sending the floor plan or 3D link, and paying the booking fee.
- After hours, an AI assistant takes the first replies (EN/SI/TA) and hands over to an agent with a summary.
- Templates and opt-in are kept per Meta policy.

**6. Revenue management / pricing assistant**
- For each project and product, track absorption (units sold per week) against the **target sales curve**, plus leads, Explorer views, site visits and holds per unit.
- Suggest price moves per product or floor band, phase escalations, and which units to promote. The model combines the sales target, the time value of money, and value rising as construction progresses.
- Show a scenario simulator: revenue and cash flow if Tower B's 2BR price goes +3% vs –2%.
- **It only suggests.** Changes still go through the price-list approval workflow.

**7. Home-loan module**
- Pre-qualification calculator using current bank rates (a rate table the team keeps up to date). Shows max loan, monthly repayment, and the down payment needed vs our payment plan.
- Bank partner referral pipeline, document checklist, and loan status tracking up to disbursement into our account.
- Covers EPF housing loan guarantee guidance, non-resident (NRFC) borrower rules, and switching a condo loan to a primary mortgage on completion.
- **Rate-shock check** in the quote: "if rates rise 1%, your instalment becomes…".

**8. Diaspora & foreign buyer hub**
- Multi-currency quotes with the FX rate and date shown, plus an optional "fixed LKR" plan.
- **Remote purchase workflow:** e-KYC with passport, remittance proof through an Inward Investment Account, a power-of-attorney workflow, and courier/e-sign for documents.
- Virtual handover by live video with a snag list.
- Agents' working hours are matched to buyer time zones (Australia, UK, Middle East, Canada, Italy, Maldives).
- Diaspora events and roadshow lead capture (QR codes at stands, offline-capable).

**9. Owner lifecycle: the 300,000-customer advantage**
- An owner app after handover: condo service, amenity booking, notices, and a marketplace for maintenance services.
- **Rent-out & resale desk:** owners list units for rent or resale. The developer takes a fee or uses it for leads, and there's an investor dashboard showing estimated rent, yield and an indicative value trend.
- **Referral rewards:** the owner earns cash or service-charge credit when a referral books, tracked in the commission engine.
- **Upgrade path:** move from a land plot to a house, or a 1BR to a 2BR, with the existing equity transferred via the Unit Transfer logic.

**10. Market & cost intelligence**
- Quarterly import of CBSL real estate market analysis indices, plus our own notes on competitor launches and prices (manual entry or allowed sources only).
- These feed the pricing assistant, Creative Hub content ("Colombo condo index up X%") and land-bank valuations.
- A **construction cost index** per BOQ material (cement, steel, tiles) tracks supplier quotes over time, warns about budget overruns early, and feeds cost-to-complete in the revenue run.

**11. Unit Digital Passport** (product idea)
Every unit keeps one live record from sale to resale:
- specs, finishes chosen (tile and paint codes), appliance warranties, meter numbers
- deed and approval copies, handover snag history, service tickets
- floor plan and 3D model

The owner sees it in the app, and it goes with the unit on resale, which supports resale value and the resale desk.

**12. Next-best-action for agents** (product idea)
- Each lead gets a daily "do this next" suggestion from:
  - engagement signals: quote views, Explorer sessions, WhatsApp replies, site visit done
  - stock pressure: a hold expiring, a unit getting low on availability
- Agents work from a prioritised list instead of an inbox, and managers see coaching gaps.

## 7. Integrations
- **Meta Lead Ads** webhook → Lead (dedupe by E.164 phone / email / NIC) and **Conversions API** offline events (Qualified, Site Visit, Booked) with Meta lead ID; campaign ROI report (ad spend import vs booking value).
- **WhatsApp Business Cloud API** — inbound to Lead/Communication, template messages for reminders & demand letters.
- **SMS** local gateway adapter; **email** via Frappe Email Account.
- **Payments**: LankaPay (CEFTS/LankaQR/JustPay) and PayHere as `payments`-app gateway controllers; card gateway; manual foreign remittance.
- **Bank statement** CSV mappings for major Sri Lankan banks.
- **Optional:** Primavera P6 / MS Project XML import for schedules; e-signature provider.
All behind adapters with sandbox/mock modes.

---

## 8. Security & data protection
- Role profiles: Director, Finance Manager, Accountant, Sales Manager, Sales Agent, Channel Partner, Collections Officer, Project Manager, Site Engineer, Storekeeper, Legal Officer, HR, Condo Manager, Creative, Creative Lead, Customer.
- **User Permissions** scope agents to their leads/projects, partners to their submissions, customers to their own contracts (`has_permission` / `permission_query_conditions` hooks).
- Sri Lanka Personal Data Protection Act: consent & purpose fields, data-subject request workflow, retention policy, breach log; mask NIC/passport/bank fields by role; private files only.
- Audit: Frappe Version tracking on all money/status/price fields + immutable `Unit Status Log`.

---

## 9. Demo data (`bench execute prime_estate.demo.setup`)
1 land project (60 plots with GeoJSON near Colombo suburbs), 1 apartment project (2 towers × 15 floors × 8 units, procedural GLB if no model provided, SVG floor plans), 1 housing project (20 houses); 200 leads from mixed sources, 60 contracts with varied plans, receipts, arrears, 2 cancellations, 1 transfer; BOQ, budget, 3 contractors, progress claims, milestones; users for every role (listed in README).

---

## 10. Tests & quality
Server tests for: hold concurrency, pricing, schedule generation, milestone-triggered invoicing, allocation, dunning/interest, cancellation reversal, revenue run maths, retention, EPF/ETF/APIT, commissions, permission scoping. E2E: lead → site visit → hold → booking → contract → invoice → payment → milestone → revenue run → handover. CI (GitHub Actions) runs `bench run-tests`, linters (ruff, eslint, prettier) and the SPA build.

---

*Tax, payroll and legal values (VAT, SSCL, EPF/ETF, APIT, stamp duty, foreign ownership rules, UDA/CMA steps) must be confirmed by a Sri Lankan tax adviser and lawyer before go-live. Keep them as configuration.*
