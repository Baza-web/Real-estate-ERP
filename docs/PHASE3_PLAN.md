# Phase 3 Plan — Unit Explorer 3D

The master prompt's phase table (`docs/BUILD_PROMPT.md` Section 11, item 3) names Phase 3
**"Unit Explorer 3D"**: *"masterplan map, 3D building, 3D floor/unit walk, unit sheet +
calculator, public widget, Floor Plan Model + `floorplan_engine` (walk grid, path to room,
guided tour, room-type map, room areas, auto-furnish)."* The full detail is Section 5 and 5.1.

Phase 0 already shipped a stand-in for all of this so the site had *something* to show: a
`/explore/<slug>` 3D/2D page (`services/explorer.py`), and `services/floorplan.py`, whose own
docstring says it plainly — *"Phase 0 floor plans are procedurally generated placeholders only
... Phase 3 replaces this module wholesale."* A buyer today sees a rectangle-per-room layout
derived from bedroom/bathroom counts, not the architect's actual plan. This phase is that
replacement, plus the `floorplan_engine` the explorer is built on, plus one addition not in the
master prompt (3g).

Same discipline as Phase 2: ordered sub-stages, each shippable (tests/lint/migrate/demo/
browser-check) on its own. **3g has no dependency on 3a–3f** — it only needs data we already
have (`Development Project.map_location`, `Property Unit.facing`) — so it can ship first, in
parallel, or last; it's called out separately for that reason.

## Sub-stages

**3a. `Floor Plan Model` doctype + Plan Mapper.** One JSON-holding doctype per Project Product:
levels → rooms (polygon + room type: living/bedroom/kitchen/bath/balcony) → walls (thickness,
height) → openings (doors, windows) → furniture objects — the structured-scene idea borrowed
from House3D's design (not its code; see Section 5's own rule: study House3D as a reference
only, it's an archived C++/OpenGL renderer tied to the no-longer-distributed SUNCG dataset, and
cannot run in a browser). A Desk page (Plan Mapper) lets an admin upload a masterplan image /
floor-plan SVG or PDF / GLB and draw-and-snap polygons onto units, in preference order: (1) an
architect's IFC export, parsed server-side with `web-ifc` or IfcOpenShell; (2) a traced DXF/SVG;
(3) a ready-made GLB with conventionally-named meshes (`B1_F07_U03`). **This sub-stage is a real
data-acquisition dependency, not just code** — it needs the team to actually have or get
architect plans per project; until then, `floorplan.py`'s placeholder keeps serving.

**3b. `floorplan_engine` (5.1, ported from House3D, Apache-2.0).** `prime_estate/floorplan_engine/`
(Python) and `packages/floorplan-engine` (TypeScript, same algorithms, browser-side), each
function ported/adapted from a specific `House3D/house.py` part, Apache-2.0 notice kept in every
ported file and House3D credited in the README:
- `build_walk_grid(plan, cell_cm=10)` — collision grid for first-person walk + mini-map
- `path_to_room(plan, start, room_type)` — "jump to room" buttons + an automatic guided tour
- `room_type_map(plan)` — colour-by-room 2D plans, brochure layouts, thumbnails
- `room_areas(plan)` — auto area calc, flagged if more than 2% off the unit's stated carpet area
- `furniture_catalog` + `auto_furnish(plan)` — starting furniture list per room type, for
  rendering an empty unit as furnished

Not ported: House3D's C++ renderer, SUNCG model IDs, or its RL navigation code (`roomnav.py`).

**3c. Masterplan map + 3D building.** MapLibre masterplan/land map from each project's
`masterplan_geojson`, coloured by unit status, with hover tooltips and live filters. 3D building
view: the project's GLB, meshes mapped to floor/unit via the existing `mesh_name` field,
orbit/zoom, floors coloured by availability, click-a-floor "exploded" slide-out, a sun-position
toggle (a lighting preset, not the sun-hours *calculation* — see 3g for that), and a day/night
lighting switch.

**3d. 2D SVG plan + 3D floor/unit walk.** 2D: SVG per unit via the existing `svg_element_id`
field, coloured by status (already partly in place from Phase 0). 3D: walls/openings/furniture
extruded from the Floor Plan Model (3a) in Three.js, a furnished/empty toggle, a material/finish
switcher (tile/flooring choice, optionally feeding an upgrade price), first-person walk mode
using `build_walk_grid`/`path_to_room` (3b), a measure tool, and a 360°/Matterport embed slot
when one exists for that unit.

**3e. Unit sheet + calculator.** Layout, areas, view, facing, a live price breakdown reusing
Phase 2a's pricing engine, a payment-plan calculator (LKR + the buyer's own currency), compare
up to 3 units side by side, a WhatsApp share link, Hold / Reserve / Book-a-site-visit actions
(reusing Phase 1's `unit_status.transition()` and Phase 2b's booking flow), and a brochure PDF.

**3f. Public widget + rules.** An embeddable version of the Explorer for use outside the main
site. Carries forward the Phase 0 guest-data boundary in `services/explorer.py` unchanged (never
serialize a full document to a guest; non-Available units show no price): live status via
`frappe.realtime`, public mode shows only Available/Sold + list price (no discounts, holders,
cost), Draco compression + lazy loading + LOD, a 2D fallback when WebGL is unavailable, tuned to
stay smooth on a mid-range Android phone.

**3g. Sunlight hours per unit (new — not in the master prompt).** What prompted this: looking at
`SeanWong17/building-sunlight-simulator` (a standalone, MIT-licensed browser tool that traces a
floor plan, sets lat/long + date/time, and renders shadows plus a per-unit sunlight-hours
heatmap) as a *design reference only* — same rule as House3D: study it, don't depend on it. Its
own README is explicit that its numbers are estimates, not compliance conclusions, and ours
carries the identical caveat.

A buyer currently sees `facing: "North-East"` as a bare label. This sub-stage turns that into
something useful:
- `services/sunlight.py`: `estimate_sun_exposure(project, facing)` computes sun azimuth/altitude
  across a day for each of 3 reference dates (June solstice, December solstice, equinox), using
  the project's `Development Project.map_location` latitude (a Geolocation field we already
  collect) and the Python `astral` library (pure-Python, no GPU/3D renderer, no new infra). A
  unit is "in direct sun" whenever the sun's azimuth falls inside a window centred on its
  `facing` direction.
- Output is a qualitative read per unit — e.g. "Morning sun", "Afternoon sun", "All-day", "Low
  direct sun" — per season, not literal rendered shadows.
- Shown as a small "Sun Exposure" block on the Unit Sheet (3e), next to `facing`/`view_tags`.
- Explicitly **out of scope here**: real shadow-casting against the building's own massing or
  neighbouring buildings — that needs accurate building/neighbour geometry we don't have a
  source for yet (no `total_floors`-derived height data today), so it stays a location +
  orientation estimate, not a 3D ray-traced render. If the team gets real massing data later,
  revisit as a follow-up that layers onto the Floor Plan Model (3a) and 3D building (3c) instead
  of replacing this.
- Tests: known (latitude, facing) pairs produce the expected qualitative bucket; a unit with no
  `facing` set returns no exposure data instead of guessing.

## Risks / open questions for the owner

- 3a is gated on actually having architect floor plans (IFC/DXF/GLB) per project — this is a
  data problem, not a code problem; which projects have usable files needs to be checked first.
- 3b's `room_areas()` mismatch threshold (2%) is illustrative, same caveat as every other
  placeholder number in this build — confirm with whoever signs off on carpet-area disclosures.
- 3g is a location/orientation estimate, not a guarantee of actual sunlight a unit will receive;
  the public-facing copy needs a visible disclaimer, same pattern as "artist's impression" on
  renders.
- 3c/3d need real GLB/SVG assets per project before they can replace the Phase 0 placeholder —
  same data dependency as 3a.

## Test plan (3g, since it can ship independently of the rest)

- A unit facing a given direction in a given hemisphere/latitude gets the expected qualitative
  sun-exposure bucket for each of the 3 reference dates.
- A unit with `facing` unset returns `None`/no block, never a fabricated default.
- A project with no `map_location` set returns the same — no guessed coordinates.
