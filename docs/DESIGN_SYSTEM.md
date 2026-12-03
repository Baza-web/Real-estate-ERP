# Public-site UI pattern: structure borrowed, palette is per-project

This documents a layout/motion pattern applied to Reality Flow's public
website (`/projects`, `/projects/<slug>`, `/my-units`, `/orders/<name>`) so it
can be reused on other projects without re-deriving it each time.

**Origin**: structural and motion ideas only, adapted from a well-known
modern "landing page" reference template (Adrian Hajdin's GPT3 landing page).
None of that template's literal colors, fonts, or React/JS code were copied —
only the section conventions and interaction patterns below. Each project
keeps its own brand palette; only the *shapes* are reused.

## The pattern

1. **Sticky branded navbar** — logo mark + wordmark on the left, links on the
   right, `backdrop-filter: blur()` + translucent background, pinned via
   `position: sticky; top: 0`. Below ~700px, links collapse behind a
   hamburger button that toggles a dropdown panel (plain CSS class toggle via
   a few lines of vanilla JS — no framework needed).
2. **Hero with a radial glow** — a large headline (with one phrase set in a
   brand-color gradient via `background-clip: text`), a short subline, over a
   soft `radial-gradient` blob in the brand color sitting behind the content
   (`::before` pseudo-element, `pointer-events: none`, so it never blocks
   clicks).
3. **Card grids with a corner-glow accent** — existing card components get a
   small blurred radial-gradient glow in one corner (`::after`), plus a hover
   lift (`translateY(-2px)`) and border-color shift to the brand accent.
4. **Bordered CTA banner** — a single centered box, 1px brand-tinted border,
   soft fill, its own glow `::before`, short headline + one line of copy +
   one button. Used once per page, right before the footer.
5. **Multi-column footer** — a thin gradient divider bar
   (`transparent → brand-color → transparent`) above a 4-column grid (brand
   blurb + 2–3 link columns), collapsing to 2 columns on mobile, with a
   centered copyright line below a faint top border.
6. **Scroll-reveal on entry** — sections/cards start at
   `opacity: 0; transform: translateY(16px)` and transition to their resting
   state when an `IntersectionObserver` reports them ~15% visible. Always
   paired with a `@media (prefers-reduced-motion: reduce)` override that
   disables it outright, and a feature-detection fallback that reveals
   everything immediately if `IntersectionObserver` isn't available.

## Reusing this on another project

Nothing here is Reality Flow-specific except the `--pe-*` custom-property
names and the literal gold/black values. To reuse:

1. Keep (or define) that project's own brand custom properties, e.g.
   `--brand-bg`, `--brand-accent`, `--brand-accent-soft`.
2. Recreate the six building blocks above using *that* project's colors in
   place of `--pe-gold`/`--pe-black` — the radial-gradient glows, the
   gradient-text stops, the CTA border/fill, and the footer divider all just
   need their `rgba()`/`var()` references swapped.
3. Copy `prime_estate/public/js/site.js` as-is — it's generic (just toggles
   `.pe-nav-open` / `.pe-in-view` classes based on selectors), only the CSS
   class names need to match whatever prefix the new project uses.
4. Keep any page that already has its own full-bleed/immersive chrome (e.g.
   a 3D viewer) out of this pattern — don't force the sticky nav/footer onto
   a page designed to not have one.

Reference implementation: `prime_estate/public/css/prime_estate.css` (search
for `.pe-nav`, `.pe-hero`, `.pe-cta`, `.pe-footer`, `.pe-reveal`) and
`prime_estate/public/js/site.js`.
