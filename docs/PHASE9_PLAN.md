# Phase 9 Plan — UI/UX Pass

The user asked, in so many words, to "make the ERP look and [be] more easy to use," then
confirmed (via two multi-select questions) full breadth: all four surfaces -- the public
website, the 3D/2D Unit Explorer, the buyer portal, and the desk (staff backend) -- across
all four aspects -- visual polish, navigation/findability, form usability, and
mobile/responsive. That is too broad to design from guesses, so each surface was audited
first (four parallel read-only passes over the actual code, not generic UX advice) before
writing this plan. Findings below are summarized from those audits; file:line references are
as of the audit, re-check before editing since line numbers drift.

Four independently-shippable sub-stages, one per surface, in descending order of
visitor-facing impact: **9a Public Website → 9b 3D/2D Explorer → 9c Buyer Portal → 9d Desk**.
Each ships through the full house-style sequence (code → demo data if applicable → tests →
lint → migrate → `bench execute prime_estate.demo.setup` → run tests → browser-check → commit
→ push) before the next one starts.

A few findings from the audits are **explicitly deferred past Phase 9**, flagged where they
come up below -- they're real net-new features (a payment gateway integration, PDF receipt
generation), not polish, and a UI/UX pass should not quietly grow into building them
unscoped. They're listed at the end as Phase 10 candidates.

## 9a — Public Website

Highest impact: this is the only surface a prospective buyer sees before they've engaged a
sales executive at all, and the audit found there is currently **no way for a visitor to
leave contact information anywhere on the site** -- every CTA just links deeper into the
site, never to a lead-capture form.

1. **Public enquiry / site-visit-request form** (`www/projects/project.html`, new whitelisted
   endpoint). The highest-impact gap: zero lead capture today. A small form (name, phone,
   email, preferred project/unit type, optional message) posting to a new
   `@frappe.whitelist(allow_guest=True)` endpoint in `services/explorer.py` or a new
   `services/leads.py`, creating a `Site Visit` (the doctype already exists, Phase 2b) with
   `lead_source` set so Phase 2f's routing (`services/lead_routing.py`) picks it up exactly
   like any other inbound lead. No new doctype needed -- reuse what Phase 2b/2f already
   built, just give the public site an actual door into it.
2. **Project/unit filter on `/projects`** (`www/projects/index.html`). Currently a flat,
   unordered grid of every published project. Add a simple server-side `?type=`/`?city=`
   query-param filter (the controller already has the project list; this is a `filters` dict
   change plus a small filter-chip UI, not a new search service).
3. **Shared Jinja footer/nav partial.** The footer is duplicated verbatim across
   `index.html`/`project.html` (and will be duplicated again by every page 9a/9c touch) --
   extract to a `{% include "templates/includes/footer.html" %}` once, fix the dead `Legal`
   `href="#"` link in that one place.
4. **Breadcrumb on `project.html`.** No "Projects / <name>" trail today.
5. Mobile: collapse `.pe-footer-grid` to a true single column under the existing 700px
   breakpoint (currently stops at an awkward 2-up); add a ~768-900px tablet breakpoint for
   `.pe-grid`/`.pe-footer-grid`; enlarge `.pe-nav-toggle` to a ≥44px tap target; reduce
   `.pe-hero` vertical padding under the mobile breakpoint.
6. Polish: `loading="lazy"` on gallery/card images; placeholder art for a Product/Gallery
   card with no image so grid rows don't have ragged heights; move the hero's one inline
   `style=` gradient to a CSS class for consistency with the rest of the stylesheet.

## 9b — 3D/2D Unit Explorer

The audit's headline finding: the gap between this Explorer and the reference reel that
prompted the whole Phase 9 ask isn't really a *polish* gap, it's that `explorer.bundle.js`
**never reads `data.sample_floor_plan`** at all (confirmed by grep -- zero references)
despite `services/explorer.py`/`services/floorplan.py` already computing and returning it.
Building a real "step inside the unit" interior view is Phase 3 scope (real architect
floor plans, gated on the business having IFC/DXF/GLB files -- see `CLAUDE.md`'s "Still
open"). What Phase 9b *can* ship now, using what already exists:

1. **Floor/unit picker dropdown** in the topbar, populated from `data.towers[].floors[]`,
   calling the existing floor-selection logic directly instead of requiring a raycast hit on
   a distant 15-floor tower mesh. The single cheapest, highest-value step toward the
   reference reel's UX (which is exactly this dropdown).
2. **A real CTA in the unit panel** -- "Book a Viewing" / "Enquire," wired to the same
   public lead-capture endpoint 9a builds. Today `showUnit()`'s template has zero
   `<button>`/`<a>` besides close; a guest who finds a unit they like has no path to act.
3. **Status-color legend** -- the only signal distinguishing unit status today is a fill
   color with no key, worse under the dusk/night lighting presets' warm tint.
4. Fix or remove the breadcrumb (`explorer.bundle.js:767-772`): styled as clickable, no
   handler ever attached -- a dead affordance is worse than none.
5. Minimal basic 2D room-layout render of `sample_floor_plan` inside the unit panel --
   not the real Phase 3 interior view, just surfacing data this service already computes
   and currently throws away, labeled per its own `floorplan.py` disclaimer as a
   placeholder layout. Medium/large effort; do this one last within 9b and only if the
   above ship cleanly first.
6. Mobile: Walk Mode (`PointerLockControls`, keyboard-only) is shown unconditionally but
   doesn't function on touch at all -- hide/replace it on touch devices. Make the topbar
   (back link + lighting pills + walk button) wrap/stack below ~480px instead of
   overflowing. Add a one-time pinch/rotate gesture hint on first mobile load.
7. Replace the 3-button day/dusk/night preset with a continuous slider (closer to the
   reference reel's feel), interpolating between the same existing lighting presets --
   cosmetic, do last.

## 9c — Buyer Portal

A buyer checking what they still owe is very plausibly on a phone, and the audit's
highest-impact finding is exactly that: the payment-schedule table has no mobile handling
at all.

1. **Mobile-friendly payment schedule table** (`.pe-table` in `prime_estate.css`, used by
   `www/orders/order.html`). Currently `white-space: nowrap` on 5 money-heavy columns with
   only a bare `overflow-x: auto` and no scroll affordance -- a buyer on a phone can silently
   see 2-3 of 5 columns and not realize there's more. Either a stacked card-per-row mobile
   layout or, at minimum, a visible scroll-shadow/"swipe to see more" hint.
2. **A contact/support link** in the portal footer or hero (WhatsApp/phone/email) -- today
   the portal's footer is the same dead-link block as the public site's, so a buyer confused
   about an overdue instalment has no in-app path to reach anyone.
3. **Overdue visual state** on past-due schedule rows -- outstanding balance is shown three
   times per order page already, but nothing flags *lateness* at a glance.
4. Surface the unit's hero photo on `/my-units` cards via the existing
   `services/unit_media.py` (already built for the desk form in Phase 4d) -- every card is
   currently pure text even though the data to put a photo there already exists.
5. Breadcrumb/back-link from `/orders/<name>` to `/my-units`; restyle the order page's
   plain-text "Summary" block to match the schedule table's visual weight.

## 9d — Desk (staff backend)

Lowest external visibility, but real daily friction for the Sales/Accounts team. Frappe's
own desk chrome is out of scope for responsiveness complaints per se (it's a desktop tool by
design) -- only concrete, scoped findings below.

1. **Add `Contract Cancellation` and `Unit Transfer` shortcuts to the Sales Pipeline
   workspace** (`fixtures/workspace.json`). Both Phase 8 doctypes are reachable only via a
   Sale Contract form button or a manual search today -- a Sales Manager browsing the
   workspace cold has no link to either, and no visual cue they even exist as separate
   doctypes.
2. **Group the Sales Pipeline workspace's shortcuts into labeled sub-sections** (Pipeline /
   Post-Sale / Reports) instead of one flat 12-14-identical-weight-card grid, once the two
   new shortcuts above make it 14.
3. **Visually distinguish higher-stakes form buttons.** Cancel Contract / Transfer Unit
   currently render with the exact same `frm.add_custom_button()` styling as Grant Portal
   Access / Record Payment on the same Sale Contract form -- give the two higher-stakes
   actions a distinct (e.g. outline/`btn-danger`-adjacent) style, and add a `frappe.confirm()`
   step before they jump to `frappe.new_doc(...)`, for consistency with how Commission
   Entry's "Mark Paid" already confirms.
4. Add a success toast to `property_unit.js`'s `generate_unit_qr` callback -- it currently
   succeeds silently with only a field reload as feedback, unlike every other button on this
   form.
5. Factor `property_unit.js`'s inline gallery/video-grid styles into a shared CSS class
   (`public/css/`) rather than inline `style=` attributes, so a future form adding a media
   grid doesn't duplicate it again.
6. A basic responsive breakpoint for the Project Dashboard / Group Dashboard pages' chart and
   stat-panel layout at tablet width -- low priority (these are Manager-only, not a daily
   Sales Executive tool), do last if time remains.

## Deferred past Phase 9 (Phase 10 candidates, not polish)

Flagged by the audits as real new scope, not a UI/UX fix -- noted here so they aren't lost,
not silently pulled into this phase:

- A downloadable PDF receipt per paid schedule row, from the buyer portal.
- An online "Pay Now" / payment-gateway integration from the buyer portal (the desk already
  has "Record Payment" for staff; buyers have no self-serve equivalent).
- A real "step inside the unit" 2D/3D interior view for the Explorer, built from actual
  architect floor plans -- this is Phase 3a-3f, already gated on the business providing
  IFC/DXF/GLB files per project, not on code; 9b's `sample_floor_plan` surfacing above is a
  cheap partial step toward it using only what already exists, not a substitute for it.
