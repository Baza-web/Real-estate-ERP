/* Prime Estate — 3D project explorer.
 *
 * Builds a live 3D model of a project from its units (towers for apartments, plots for land,
 * houses for housing/villas), coloured by availability. Clients can orbit, filter, tap a unit
 * and see its details, price and interior ideas. Availability refreshes from the ERP every
 * few seconds. A keyboard-accessible grid view is always available and is the fallback when
 * WebGL is not.
 */
import * as THREE from "./vendor/three.bundle.min.js";

const COLORS = { available: 0x34d399, reserved: 0xf59e0b, sold: 0x6b635c, unreleased: 0x3b3632 };
const LABELS = { available: "Available", reserved: "Reserved", sold: "Sold", unreleased: "Not released" };
const GOLD = 0xd4a84b;
const BG = 0x171412;
const POLL_MS = 15000;
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function h(tag, attrs, ...kids) {
	const el = document.createElement(tag);
	for (const [k, v] of Object.entries(attrs || {})) {
		if (v === null || v === undefined || v === false) continue;
		if (k === "class") el.className = v;
		else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
		else el.setAttribute(k, v === true ? "" : v);
	}
	for (const kid of kids.flat()) {
		if (kid === null || kid === undefined || kid === false) continue;
		el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
	}
	return el;
}

async function call(method, params) {
	const res = await fetch(`/api/method/prime_estate.api.${method}?` + new URLSearchParams(params), {
		headers: { Accept: "application/json" },
	});
	if (!res.ok) throw new Error(`HTTP ${res.status}`);
	return (await res.json()).message;
}

const groupBy = (list, fn) => {
	const map = new Map();
	for (const item of list) {
		const key = fn(item);
		if (!map.has(key)) map.set(key, []);
		map.get(key).push(item);
	}
	return map;
};

export async function mount(el) {
	if (!el || el.dataset.mounted) return;
	el.dataset.mounted = "1";
	el.classList.add("pe-x");
	const loading = h("div", { class: "pe-x-loading", role: "status" }, "Loading 3D view…");
	el.append(loading);
	try {
		const data = await call("explorer_data", { project: el.dataset.project });
		loading.remove();
		return new Explorer(el, data);
	} catch (e) {
		loading.textContent = "The 3D view is unavailable right now. Please try again shortly.";
		console.error(e);
	}
}

class Explorer {
	constructor(el, data) {
		this.el = el;
		this.data = data;
		this.units = new Map(data.units.map((u) => [u.code, u]));
		this.products = new Map(data.products.map((p) => [p.name, p]));
		this.state = { product: null, availableOnly: false, floor: null, selected: null, hover: null, view: "3d" };
		this.objs = new Map();
		this.cells = new Map();
		this.pickables = [];
		this.isTowers = data.project.type === "Apartment" || data.units.some((u) => u.floor);
		this.money = (v) => `${data.project.currency} ${Math.round(v).toLocaleString("en-US")}`;

		this.buildUI();
		this.buildGrid();
		try {
			this.init3D();
		} catch (e) {
			console.warn("3D view not available, using grid view", e);
			this.no3d = true;
			this.viewBtns.remove();
			this.hint.remove();
			this.setView("grid");
		}
		this.refreshAll();
		this.updateCounts(data.counts);
		this.startPolling();

		const wanted = new URLSearchParams(location.search).get("unit");
		if (wanted && this.units.has(wanted)) this.select(wanted, { focus: true });
	}

	// ------------------------------------------------------------------ UI
	buildUI() {
		const { project, products } = this.data;
		const chip = (label, value) =>
			h("button", {
				type: "button", class: "pe-x-chip", "aria-pressed": String(this.state.product === value),
				onclick: () => { this.state.product = value; this.syncChips(); this.refreshAll(); },
			}, label);
		this.chips = h("div", { class: "pe-x-chips", role: "group", "aria-label": "Filter by home type" },
			chip("All", null), products.map((p) => chip(p.title, p.name)));
		this.chipValues = [null, ...products.map((p) => p.name)];

		this.availBtn = h("button", {
			type: "button", class: "pe-x-chip pe-x-toggle", "aria-pressed": "false",
			onclick: () => {
				this.state.availableOnly = !this.state.availableOnly;
				this.availBtn.setAttribute("aria-pressed", String(this.state.availableOnly));
				this.refreshAll();
			},
		}, h("span", { class: "pe-x-dot", "data-status": "available" }), "Available only");

		const floors = [...new Set(this.data.units.map((u) => u.floor).filter(Boolean))].sort((a, b) => b - a);
		this.floorSel = null;
		if (this.isTowers && floors.length > 1) {
			this.floorSel = h("select", {
				class: "pe-x-select", "aria-label": "Show floor",
				onchange: (e) => { this.state.floor = e.target.value || null; this.refreshAll(); },
			}, h("option", { value: "" }, "All floors"), floors.map((f) => h("option", { value: f }, `Floor ${f}`)));
		}

		const viewBtn = (label, view) => h("button", {
			type: "button", "aria-pressed": String(view === "3d"), "data-view": view,
			onclick: () => this.setView(view),
		}, label);
		this.viewBtns = h("div", { class: "pe-x-seg", role: "group", "aria-label": "View" }, viewBtn("3D", "3d"), viewBtn("Grid", "grid"));

		const back = this.el.dataset.back;
		const full = this.el.dataset.full;
		this.bar = h("div", { class: "pe-x-bar" },
			h("div", { class: "pe-x-title" },
				back && h("a", { class: "pe-x-back", href: back, "aria-label": `Back to ${project.title}` }, "←"),
				h("div", null, h("strong", null, project.title),
					h("span", { class: "pe-x-live" }, h("i", { "aria-hidden": "true" }), (this.liveText = h("span", null, "Live availability")))),
			),
			h("div", { class: "pe-x-controls" }, this.chips, this.availBtn, this.floorSel, this.viewBtns,
				full && h("a", { class: "pe-x-chip", href: full }, "Full screen ↗")),
		);

		this.stage = h("div", { class: "pe-x-stage" });
		this.gridEl = h("div", { class: "pe-x-grid", hidden: true });
		this.tooltip = h("div", { class: "pe-x-tip", hidden: true });
		this.legend = h("div", { class: "pe-x-legend", "aria-live": "polite" });
		this.hint = h("div", { class: "pe-x-hint" }, "Drag to rotate · Scroll or pinch to zoom · Tap a unit");
		this.panel = h("aside", { class: "pe-x-panel", "aria-label": "Unit details", hidden: true });
		this.el.append(this.stage, this.gridEl, this.bar, this.legend, this.hint, this.tooltip, this.panel);
	}

	syncChips() {
		[...this.chips.children].forEach((btn, i) =>
			btn.setAttribute("aria-pressed", String(this.chipValues[i] === this.state.product)));
	}

	setView(view) {
		this.state.view = view;
		this.gridEl.hidden = view !== "grid";
		this.stage.style.visibility = view === "3d" ? "visible" : "hidden";
		if (this.hint.isConnected) this.hint.hidden = view !== "3d";
		this.viewBtns.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === view)));
	}

	updateCounts(counts) {
		this.legend.replaceChildren(
			...["available", "reserved", "sold"].map((s) =>
				h("span", null, h("i", { class: "pe-x-dot", "data-status": s }), `${LABELS[s]} `, h("b", null, counts[s] ?? 0))),
		);
	}

	// ------------------------------------------------------------------ grid view (accessible + fallback)
	buildGrid() {
		const cell = (u) => {
			const btn = h("button", { type: "button", class: "pe-x-cell", onclick: () => this.select(u.code) },
				h("span", null, u.code), h("small"));
			this.cells.set(u.code, btn);
			return btn;
		};
		if (this.isTowers) {
			for (const [bname, list] of groupBy(this.data.units, (u) => u.building || "Main")) {
				const floors = groupBy(list, (u) => u.floor || 1);
				const rows = [...floors.keys()].sort((a, b) => b - a).map((f) =>
					h("div", { class: "pe-x-row" }, h("span", { class: "pe-x-floor" }, `F${f}`), floors.get(f).map(cell)));
				this.gridEl.append(h("section", null, h("h3", null, bname), rows));
			}
		} else {
			this.gridEl.append(h("section", null, h("div", { class: "pe-x-row pe-x-wrap" }, this.data.units.map(cell))));
		}
	}

	// ------------------------------------------------------------------ 3D
	init3D() {
		const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
		renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
		renderer.outputColorSpace = THREE.SRGBColorSpace;
		renderer.toneMapping = THREE.ACESFilmicToneMapping;
		renderer.setClearColor(BG);
		this.renderer = renderer;
		this.stage.append(renderer.domElement);
		renderer.domElement.setAttribute("aria-label", "3D model of the project. Use the Grid view for keyboard access.");
		renderer.domElement.setAttribute("role", "img");

		this.scene = new THREE.Scene();
		this.camera = new THREE.PerspectiveCamera(38, 1, 0.5, 5000);
		this.scene.add(new THREE.HemisphereLight(0xfff4e0, 0x1a1512, 1.15));
		const sun = new THREE.DirectionalLight(0xffe2b0, 2.1);
		sun.position.set(60, 120, 80);
		const fill = new THREE.DirectionalLight(0x9db8ff, 0.6);
		fill.position.set(-80, 40, -60);
		this.scene.add(sun, fill);

		this.model = new THREE.Group();
		this.scene.add(this.model);
		if (this.isTowers) this.buildTowers();
		else this.buildPlots(this.data.project.type !== "Land");

		const box = new THREE.Box3().setFromObject(this.model);
		const size = box.getSize(new THREE.Vector3());
		const center = box.getCenter(new THREE.Vector3());
		const radius = Math.max(size.length() / 2, 10);
		const ground = new THREE.Mesh(new THREE.CircleGeometry(radius * 6, 64), new THREE.MeshStandardMaterial({ color: 0x1f1b18, roughness: 1 }));
		ground.rotation.x = -Math.PI / 2;
		ground.position.set(center.x, -0.02, center.z);
		const grid = new THREE.GridHelper(radius * 6, 60, 0x3a332d, 0x2a2521);
		grid.position.set(center.x, 0, center.z);
		this.scene.add(ground, grid);

		const aspect = (this.stage.clientWidth || 1) / (this.stage.clientHeight || 1);
		const dist = (radius / Math.sin(THREE.MathUtils.degToRad(this.camera.fov / 2))) * 0.95 * Math.max(1, 0.85 / aspect);
		this.scene.fog = new THREE.Fog(BG, dist * 1.4, dist * 4.5);
		this.home = { target: new THREE.Vector3(center.x, this.isTowers ? center.y * 0.9 : 0, center.z) };
		this.camera.position.copy(this.home.target).add(new THREE.Vector3(0.85, this.isTowers ? 0.45 : 0.75, 1.1).normalize().multiplyScalar(dist));
		this.camera.far = dist * 12;

		const controls = new THREE.OrbitControls(this.camera, renderer.domElement);
		controls.target.copy(this.home.target);
		controls.enableDamping = true;
		controls.dampingFactor = 0.08;
		controls.maxPolarAngle = Math.PI / 2 - 0.06;
		controls.minDistance = dist * 0.18;
		controls.maxDistance = dist * 2.2;
		controls.autoRotate = !reduceMotion;
		controls.autoRotateSpeed = 0.55;
		this.controls = controls;
		this.goal = null;

		this.raycaster = new THREE.Raycaster();
		this.pointer = new THREE.Vector2();
		const dom = renderer.domElement;
		let down = null;
		dom.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; controls.autoRotate = false; });
		dom.addEventListener("pointermove", (e) => this.onHover(e));
		dom.addEventListener("pointerleave", () => this.setHover(null));
		dom.addEventListener("pointerup", (e) => {
			if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return;
			const code = this.pick(e);
			if (code) this.select(code, { focus: true });
			else this.select(null);
		});

		new ResizeObserver(() => this.resize()).observe(this.stage);
		this.resize();
		this.visible = true;
		new IntersectionObserver((entries) => { this.visible = entries[0].isIntersecting; }).observe(this.el);
		const tick = () => {
			requestAnimationFrame(tick);
			if (!this.visible || this.state.view !== "3d" || document.hidden) return;
			if (this.goal) {
				controls.target.lerp(this.goal, 0.12);
				if (controls.target.distanceTo(this.goal) < 0.05) this.goal = null;
			}
			controls.update();
			renderer.render(this.scene, this.camera);
		};
		tick();
	}

	resize() {
		const w = this.stage.clientWidth || 1, hgt = this.stage.clientHeight || 1;
		this.renderer.setSize(w, hgt, false);
		this.camera.aspect = w / hgt;
		// keep the model clear of the details panel: shift the view left on wide screens, up on phones
		const open = !this.panel.hidden;
		if (open && w > 760) this.camera.setViewOffset(w, hgt, Math.min(200, w * 0.16), 0, w, hgt);
		else if (open) this.camera.setViewOffset(w, hgt, 0, hgt * 0.2, w, hgt);
		else this.camera.clearViewOffset();
		this.camera.updateProjectionMatrix();
	}

	addBox(unit, x, y, z, w, hgt, d, { fixedColor = null } = {}) {
		let obj = this.objs.get(unit.code);
		if (!obj) {
			obj = {
				mat: new THREE.MeshStandardMaterial({ roughness: 0.55, metalness: 0.08 }),
				edge: new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.22 }),
				pos: new THREE.Vector3(x, y, z), match: true,
			};
			this.objs.set(unit.code, obj);
		}
		const geo = new THREE.BoxGeometry(w, hgt, d);
		const mesh = new THREE.Mesh(geo, fixedColor ? new THREE.MeshStandardMaterial({ color: fixedColor, roughness: 0.9 }) : obj.mat);
		mesh.position.set(x, y, z);
		mesh.userData.code = unit.code;
		if (!fixedColor) mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), obj.edge));
		this.model.add(mesh);
		this.pickables.push(mesh);
		return mesh;
	}

	static label(text) {
		const canvas = document.createElement("canvas");
		canvas.width = 512; canvas.height = 128;
		const ctx = canvas.getContext("2d");
		ctx.font = '600 56px "Cormorant Garamond", Georgia, serif';
		ctx.textAlign = "center"; ctx.textBaseline = "middle";
		ctx.fillStyle = "#d4a84b";
		ctx.fillText(text, 256, 64);
		const tex = new THREE.CanvasTexture(canvas);
		tex.colorSpace = THREE.SRGBColorSpace;
		const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false }));
		sprite.scale.set(20, 5, 1);
		return sprite;
	}

	buildTowers() {
		const FH = 3.2, D = 9, CORE = 2.6, PODIUM = 1.6;
		const dark = new THREE.MeshStandardMaterial({ color: 0x24201d, roughness: 0.9 });
		const area = (u) => u.super_area || u.carpet_area || 1;
		let cursor = 0;
		const buildings = [...groupBy(this.data.units, (u) => u.building || "Main")];
		for (const [bname, list] of buildings) {
			const perFloor = groupBy(list, (u) => u.floor || 1);
			const floors = [...perFloor.keys()].sort((a, b) => a - b);
			const maxRow = Math.max(...floors.map((f) => Math.ceil(perFloor.get(f).length / 2)));
			const W = Math.max(14, maxRow * 7.5);
			const cx = cursor + W / 2;
			floors.forEach((f, fi) => {
				const us = perFloor.get(f);
				const half = Math.ceil(us.length / 2);
				[us.slice(0, half), us.slice(half)].forEach((row, ri) => {
					const total = row.reduce((s, u) => s + area(u), 0);
					let x = -W / 2;
					for (const u of row) {
						const w = (W * area(u)) / total;
						this.addBox(u, cx + x + w / 2, PODIUM + fi * FH + 1.45, (ri ? -1 : 1) * (CORE / 2 + D / 2), w - 0.3, 2.9, D - 0.3);
						x += w;
					}
				});
			});
			const height = floors.length * FH;
			const add = (w, hgt, d, y) => {
				const m = new THREE.Mesh(new THREE.BoxGeometry(w, hgt, d), dark);
				m.position.set(cx, y, 0);
				this.model.add(m);
			};
			add(W + 4, PODIUM, 2 * D + CORE + 4, PODIUM / 2);
			add(W - 0.6, height, CORE - 0.3, PODIUM + height / 2);
			add(W + 0.8, 0.45, 2 * D + CORE + 0.8, PODIUM + height + 0.2);
			if (buildings.length > 1 || bname !== "Main") {
				const tag = Explorer.label(bname);
				tag.position.set(cx, PODIUM + height + 5, 0);
				this.model.add(tag);
			}
			cursor += W + 18;
		}
	}

	buildPlots(withHouses) {
		const units = this.data.units;
		const cols = Math.max(2, Math.ceil(Math.sqrt(units.length * 1.8)));
		const TW = withHouses ? 10 : 7, TD = withHouses ? 12 : 9, GAP = 0.6, ROAD = 6;
		const roof = new THREE.MeshStandardMaterial({ color: 0x8a4b33, roughness: 0.8 });
		units.forEach((u, i) => {
			const r = Math.floor(i / cols), c = i % cols;
			const x = (c - (cols - 1) / 2) * (TW + GAP);
			const z = r * (TD + GAP) + Math.floor(r / 2) * ROAD;
			if (!withHouses) {
				const scale = u.plot_extent ? Math.min(1, 0.72 + u.plot_extent / 55) : 0.9;
				this.addBox(u, x, 0.35, z, TW, 0.7, TD * scale);
				return;
			}
			this.addBox(u, x, 0.2, z, TW, 0.4, TD, { fixedColor: 0x2c3a2a });
			this.addBox(u, x, 2.2, z, 5.6, 3.6, 6.4);
			const cone = new THREE.Mesh(new THREE.ConeGeometry(5.2, 2.4, 4), roof);
			cone.position.set(x, 5.2, z);
			cone.rotation.y = Math.PI / 4;
			cone.scale.set(1, 1, 1.14);
			cone.userData.code = u.code;
			this.model.add(cone);
			this.pickables.push(cone);
		});
		// a few trees for scale
		const trunk = new THREE.MeshStandardMaterial({ color: 0x3b2a1e, roughness: 1 });
		const leaf = new THREE.MeshStandardMaterial({ color: 0x2f5d43, roughness: 0.9 });
		const rows = Math.ceil(units.length / cols);
		const edgeX = ((cols - 1) / 2) * (TW + GAP) + TW / 2 + 4;
		for (let r = 0; r < rows; r++) {
			const z = r * (TD + GAP) + Math.floor(r / 2) * ROAD;
			for (const side of [-1, 1]) {
				const t = new THREE.Mesh(new THREE.CylinderGeometry(0.25, 0.3, 2.2, 6), trunk);
				t.position.set(side * edgeX, 1.1, z);
				const top = new THREE.Mesh(new THREE.ConeGeometry(1.7, 4.2, 7), leaf);
				top.position.set(side * edgeX, 4.2, z);
				this.model.add(t, top);
			}
		}
	}

	pick(e) {
		const rect = this.renderer.domElement.getBoundingClientRect();
		this.pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
		this.raycaster.setFromCamera(this.pointer, this.camera);
		for (const hit of this.raycaster.intersectObjects(this.pickables, false)) {
			const code = hit.object.userData.code;
			if (this.objs.get(code)?.match) return code;
		}
		return null;
	}

	onHover(e) {
		if (e.pointerType === "touch") return;
		const code = this.pick(e);
		this.setHover(code);
		if (!code) return;
		const u = this.units.get(code), p = this.products.get(u.product);
		this.tooltip.replaceChildren(
			h("b", null, u.code), h("span", null, p ? p.title : ""),
			h("span", { class: "pe-x-badge", "data-status": u.status }, LABELS[u.status]),
			u.price ? h("span", null, this.money(u.price)) : null,
		);
		const rect = this.el.getBoundingClientRect();
		this.tooltip.style.left = `${Math.min(e.clientX - rect.left + 14, rect.width - 230)}px`;
		this.tooltip.style.top = `${e.clientY - rect.top + 14}px`;
	}

	setHover(code) {
		if (this.state.hover === code) return;
		const prev = this.state.hover;
		this.state.hover = code;
		this.tooltip.hidden = !code;
		if (this.renderer) this.renderer.domElement.style.cursor = code ? "pointer" : "grab";
		if (prev) this.applyState(prev);
		if (code) this.applyState(code);
	}

	// ------------------------------------------------------------------ state
	matches(u) {
		const s = this.state;
		return (!s.product || u.product === s.product) && (!s.availableOnly || u.status === "available")
			&& (!s.floor || String(u.floor) === String(s.floor));
	}

	applyState(code) {
		const u = this.units.get(code);
		const match = this.matches(u);
		const selected = this.state.selected === code;
		const obj = this.objs.get(code);
		if (obj) {
			const hover = this.state.hover === code;
			obj.match = match;
			obj.mat.color.setHex(COLORS[u.status]);
			obj.mat.transparent = !match;
			obj.mat.opacity = match ? 1 : 0.07;
			obj.mat.depthWrite = match;
			obj.mat.emissive.setHex(selected ? GOLD : hover ? 0xffffff : u.status === "available" ? COLORS.available : 0x000000);
			obj.mat.emissiveIntensity = selected ? 0.6 : hover ? 0.22 : u.status === "available" ? 0.14 : 0;
			obj.edge.color.setHex(selected ? GOLD : 0xffffff);
			obj.edge.opacity = !match ? 0.03 : selected ? 1 : 0.22;
			obj.mat.needsUpdate = true;
		}
		const cell = this.cells.get(code);
		if (cell) {
			cell.dataset.status = u.status;
			cell.classList.toggle("is-dim", !match);
			cell.classList.toggle("is-selected", selected);
			cell.disabled = !match;
			cell.lastChild.textContent = LABELS[u.status];
			cell.setAttribute("aria-label", `${u.code}, ${LABELS[u.status]}${u.price ? ", " + this.money(u.price) : ""}`);
		}
	}

	refreshAll() {
		for (const code of this.units.keys()) this.applyState(code);
	}

	select(code, { focus = false } = {}) {
		const prev = this.state.selected;
		this.state.selected = code;
		if (prev) this.applyState(prev);
		if (code) this.applyState(code);
		const url = new URL(location.href);
		if (code) url.searchParams.set("unit", code); else url.searchParams.delete("unit");
		history.replaceState(null, "", url);
		if (!code) { this.setPanelOpen(false); return; }
		if (focus && this.controls && this.objs.has(code)) {
			this.controls.autoRotate = false;
			const target = this.objs.get(code).pos.clone();
			if (reduceMotion) this.controls.target.copy(target); else this.goal = target;
		}
		this.renderPanel(code);
	}

	setPanelOpen(open) {
		this.panel.hidden = !open;
		this.el.classList.toggle("is-panel-open", open);
		if (this.renderer) this.resize();
	}

	renderPanel(code) {
		const u = this.units.get(code), p = this.products.get(u.product) || {};
		const { project } = this.data;
		const ideas = p.ideas || [];
		let media = null;
		if (ideas.length) {
			const img = h("img", { src: ideas[0].full, alt: ideas[0].title || "" });
			const badge = h("span", { class: "pe-x-ai", hidden: !ideas[0].ai }, "Artist's impression");
			const cap = h("figcaption", null, ideas[0].title || "");
			const thumbs = ideas.map((idea, i) => h("button", {
				type: "button", class: "pe-x-thumb", "aria-pressed": String(i === 0), "aria-label": `Show ${idea.title || "image"}`,
				onclick: (e) => {
					img.src = idea.full; img.alt = idea.title || ""; badge.hidden = !idea.ai; cap.textContent = idea.title || "";
					thumbs.forEach((t) => t.setAttribute("aria-pressed", String(t === e.currentTarget)));
				},
			}, h("img", { src: idea.thumb, alt: "", loading: "lazy" })));
			media = h("div", { class: "pe-x-media" },
				h("div", { class: "pe-x-label" }, p.ideas_label || "Gallery"),
				h("figure", null, img, badge, cap),
				ideas.length > 1 && h("div", { class: "pe-x-thumbs" }, thumbs),
				ideas.some((i) => i.ai) && h("p", { class: "pe-x-note" }, project.disclaimer));
		}

		const spec = (label, value) => value && h("div", null, h("dt", null, label), h("dd", null, value));
		const size = u.super_area ? `${Math.round(u.super_area).toLocaleString("en-US")} sq ft`
			: u.plot_extent ? `${u.plot_extent} perches` : null;
		const specs = h("dl", { class: "pe-x-specs" },
			spec("Tower", u.building), spec("Floor", u.floor), spec("Size", size),
			spec("Bedrooms", p.bedrooms), spec("Bathrooms", p.bathrooms), spec("Parking", p.parking),
			spec("Facing", u.facing), spec("Views", u.views.join(", ")), spec("Corner", u.corner ? "Yes" : null));

		let similar = null;
		if (u.status !== "available") {
			const options = this.data.units.filter((x) => x.product === u.product && x.status === "available").slice(0, 4);
			if (options.length) {
				similar = h("div", { class: "pe-x-similar" }, h("div", { class: "pe-x-label" }, `Available ${p.title || "homes"}`),
					options.map((x) => h("button", { type: "button", class: "pe-x-chip", onclick: () => this.select(x.code, { focus: true }) },
						`${x.code}${x.price ? " · " + this.money(x.price) : ""}`)));
			}
		}

		const text = `Hello, I'm interested in unit ${u.code} (${p.title || ""}) at ${project.title}.`;
		const enquire = project.whatsapp
			? h("a", { class: "pe-btn pe-btn-gold", target: "_blank", rel: "noopener", href: `https://wa.me/${project.whatsapp}?text=${encodeURIComponent(text)}` }, "Enquire on WhatsApp")
			: project.route && h("a", { class: "pe-btn pe-btn-gold", href: `/${project.route}#enquire` }, "Enquire about this unit");
		const share = h("button", { type: "button", class: "pe-btn pe-btn-ghost", onclick: async () => {
			try { await navigator.clipboard.writeText(location.href); share.textContent = "Link copied"; }
			catch { share.textContent = "Copy the page address"; }
		} }, "Share");

		this.panel.replaceChildren(...[
			h("button", { type: "button", class: "pe-x-close", "aria-label": "Close details", onclick: () => this.select(null) }, "×"),
			h("div", { class: "pe-x-head" },
				h("span", { class: "pe-x-badge", "data-status": u.status }, LABELS[u.status]),
				h("h3", null, u.code), h("p", null, p.title || "")),
			h("div", { class: "pe-x-price" },
				h("span", null, u.price ? "Price" : "Status"),
				h("strong", null, u.price ? this.money(u.price) : u.status === "available" ? "On request" : LABELS[u.status])),
			specs, media, similar,
			h("div", { class: "pe-x-actions" }, enquire, share),
		].filter(Boolean));
		this.setPanelOpen(true);
		this.panel.scrollTop = 0;
	}

	// ------------------------------------------------------------------ live updates from the ERP
	startPolling() {
		const poll = async () => {
			if (document.hidden) return;
			try {
				const res = await call("explorer_status", { project: this.data.project.name });
				let changed = 0;
				for (const [code, [status, price]] of Object.entries(res.units)) {
					const u = this.units.get(code);
					if (!u || (u.status === status && u.price === price)) continue;
					u.status = status; u.price = price; changed++;
					this.applyState(code);
				}
				this.updateCounts(res.counts);
				if (changed && this.state.selected) this.renderPanel(this.state.selected);
				this.liveText.textContent = changed ? `Updated just now · ${changed} change${changed > 1 ? "s" : ""}` : "Live availability";
				this.el.classList.remove("is-offline");
			} catch {
				this.liveText.textContent = "Reconnecting…";
				this.el.classList.add("is-offline");
			}
		};
		setInterval(poll, POLL_MS);
		document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
	}
}
