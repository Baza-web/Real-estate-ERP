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
const TINT = { available: 0x9af0cb, reserved: 0xffd08a, sold: 0x5a544e, unreleased: 0x3b3632 };
const STRIP = {
	available: new THREE.Color(0x34d399).multiplyScalar(2.6),
	reserved: new THREE.Color(0xf59e0b).multiplyScalar(2.6),
	sold: new THREE.Color(0x2a2623),
	unreleased: new THREE.Color(0x1c1a18),
};
const UP = new THREE.Vector3(0, 1, 0);
const GOLD_HDR = new THREE.Color(0xd4a84b).multiplyScalar(3.5);
const LOW = /Mobi|Android/i.test(navigator.userAgent) && (navigator.hardwareConcurrency || 4) <= 4;

/* Lighting presets. "glow" scales every light source in the scene (lobby, lamps, pool, city). */
const TIMES = {
	day: { top: 0x2c6cc2, mid: 0x86b8ea, hor: 0xdcecf7, sun: 0xfff0d2, sunI: 3.4, sunPos: [0.55, 0.8, 0.45], hemiSky: 0xcfe2ff, hemiGround: 0x7a7064, hemiI: 1.0, fog: 0xcfdeea, lit: 0.05, litI: 0.5, glow: 0.12, bloom: 0.18, exposure: 0.92, env: 1.0 },
	dusk: { top: 0x0a1030, mid: 0x3d2c68, hor: 0xf08d55, sun: 0xff9a5a, sunI: 2.2, sunPos: [-0.62, 0.12, -0.78], hemiSky: 0x5563b0, hemiGround: 0x14121a, hemiI: 0.6, fog: 0x7a4f5a, lit: 0.55, litI: 0.85, glow: 1.0, bloom: 0.42, exposure: 0.95, env: 0.8 },
	night: { top: 0x02040b, mid: 0x0a1026, hor: 0x1c2648, sun: 0x9db2ff, sunI: 0.6, sunPos: [0.45, 0.7, -0.5], hemiSky: 0x28335f, hemiGround: 0x07080c, hemiI: 0.4, fog: 0x080b18, lit: 0.7, litI: 1.0, glow: 1.15, bloom: 0.55, exposure: 1.0, env: 0.5 },
};

function planLabel(title, sub) {
	const c = document.createElement("canvas");
	c.width = 512; c.height = 160;
	const g = c.getContext("2d");
	g.font = '600 44px "Montserrat", system-ui, sans-serif';
	const tw = Math.min(500, Math.max(g.measureText(title).width, 230) + 48);
	g.fillStyle = "rgba(12,10,9,.78)";
	g.beginPath(); g.roundRect(256 - tw / 2, 8, tw, 144, 28); g.fill();
	g.textAlign = "center"; g.textBaseline = "middle";
	g.fillStyle = "#ffffff"; g.fillText(title, 256, 58, 470);
	g.font = '500 34px "Montserrat", system-ui, sans-serif';
	g.fillStyle = "#e6c98a"; g.fillText(sub, 256, 112);
	const tex = new THREE.CanvasTexture(c);
	tex.colorSpace = THREE.SRGBColorSpace;
	const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false }));
	sprite.scale.set(1.9, 0.6, 1);
	sprite.renderOrder = 10;
	return sprite;
}

function hash(text) {
	let hsh = 2166136261;
	for (let i = 0; i < text.length; i++) hsh = Math.imul(hsh ^ text.charCodeAt(i), 16777619);
	return ((hsh >>> 0) % 100000) / 100000;
}

/* Procedural curtain-wall textures: glass panels with mullions, plus "lights on" variants. */
function facadeTextures() {
	const W = 256, H = 128, COLS = 4;
	const make = (draw) => {
		const c = document.createElement("canvas");
		c.width = W; c.height = H;
		draw(c.getContext("2d"));
		const t = new THREE.CanvasTexture(c);
		t.colorSpace = THREE.SRGBColorSpace;
		t.wrapS = t.wrapT = THREE.RepeatWrapping;
		t.anisotropy = 4;
		return t;
	};
	const base = make((g) => {
		g.fillStyle = "#1a2029"; g.fillRect(0, 0, W, H);
		for (let i = 0; i < COLS; i++) {
			const x = i * (W / COLS);
			const grad = g.createLinearGradient(0, 0, 0, H);
			grad.addColorStop(0, "#5f7f9c"); grad.addColorStop(0.55, "#33485c"); grad.addColorStop(1, "#1e2c3a");
			g.fillStyle = grad; g.fillRect(x + 3, 5, W / COLS - 6, H - 24);
			g.fillStyle = "#2a2f36"; g.fillRect(x + 3, H - 17, W / COLS - 6, 14);
		}
	});
	const lit = [0, 1, 2, 3, 4].map((v) => make((g) => {
		g.fillStyle = "#000"; g.fillRect(0, 0, W, H);
		for (let i = 0; i < COLS; i++) {
			const r = hash(`lit${v}-${i}`);
			if (r < 0.3) continue;
			const x = i * (W / COLS);
			const grad = g.createLinearGradient(0, 0, 0, H);
			const warm = r > 0.8 ? ["#fff1d0", "#ffc27a"] : r > 0.5 ? ["#ffd9a0", "#ff9d45"] : ["#a86a2e", "#5c3412"];
			grad.addColorStop(0, warm[0]); grad.addColorStop(1, warm[1]);
			g.fillStyle = grad; g.fillRect(x + 3, 5, W / COLS - 6, H - 24);
			g.fillStyle = "rgba(0,0,0,.45)"; g.fillRect(x + 3, 5, (W / COLS - 6) * (0.15 + hash(`cur${v}${i}`) * 0.35), H - 24);
		}
	}));
	const city = make((g) => {
		g.fillStyle = "#000"; g.fillRect(0, 0, W, H);
		for (let y = 6; y < H; y += 10) for (let x = 5; x < W; x += 9) {
			const r = hash(`c${x}-${y}`);
			if (r > 0.8) { g.fillStyle = r > 0.95 ? "#ffe9c4" : r > 0.88 ? "#c98a3e" : "#5f6f9a"; g.fillRect(x, y, 4, 5); }
		}
	});
	city.repeat.set(1, 2);
	return { base, lit, city };
}
const LABELS = { available: "Available", reserved: "Reserved", sold: "Sold", unreleased: "Not released" };
const GOLD = 0xd4a84b;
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
		this.state = { product: null, availableOnly: false, floor: null, selected: null, hover: null, view: "3d", tint: false };
		this.time = "dusk";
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
			this.timeBtns.remove();
			this.tintBtn.remove();
			this.cine.remove();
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

		this.tintBtn = h("button", {
			type: "button", class: "pe-x-chip pe-x-toggle", "aria-pressed": "false",
			onclick: () => {
				this.state.tint = !this.state.tint;
				this.tintBtn.setAttribute("aria-pressed", String(this.state.tint));
				this.refreshAll();
			},
		}, "Colour by status");
		const timeBtn = (label, time) => h("button", {
			type: "button", "aria-pressed": String(time === this.time), "data-time": time, onclick: () => this.setTime(time),
		}, label);
		this.timeBtns = h("div", { class: "pe-x-seg", role: "group", "aria-label": "Time of day" },
			timeBtn("Day", "day"), timeBtn("Dusk", "dusk"), timeBtn("Night", "night"));
		this.cine = h("div", { class: "pe-x-cine", "aria-hidden": "true" },
			h("span", null, [project.type, project.city].filter(Boolean).join(" · ")), h("strong", null, project.title));

		const back = this.el.dataset.back;
		const full = this.el.dataset.full;
		this.bar = h("div", { class: "pe-x-bar" },
			h("div", { class: "pe-x-title" },
				back && h("a", { class: "pe-x-back", href: back, "aria-label": `Back to ${project.title}` }, "←"),
				h("div", null, h("strong", null, project.title),
					h("span", { class: "pe-x-live" }, h("i", { "aria-hidden": "true" }), (this.liveText = h("span", null, "Live availability")))),
			),
			h("div", { class: "pe-x-controls" }, this.chips, this.availBtn, this.floorSel, this.tintBtn, this.timeBtns, this.viewBtns,
				full && h("a", { class: "pe-x-chip", href: full }, "Full screen ↗")),
		);

		this.stage = h("div", { class: "pe-x-stage" });
		this.gridEl = h("div", { class: "pe-x-grid", hidden: true });
		this.tooltip = h("div", { class: "pe-x-tip", hidden: true });
		this.legend = h("div", { class: "pe-x-legend", "aria-live": "polite" });
		this.hint = h("div", { class: "pe-x-hint" }, "Drag to rotate · Scroll or pinch to zoom · Tap a unit");
		this.panel = h("aside", { class: "pe-x-panel", "aria-label": "Unit details", hidden: true });
		this.planTitle = h("strong");
		this.planTag = h("span", { class: "pe-x-live" });
		this.planChips = h("div", { class: "pe-x-chips" });
		this.planBar = h("div", { class: "pe-x-bar pe-x-planbar", hidden: true },
			h("div", { class: "pe-x-title" },
				h("button", { type: "button", class: "pe-x-back", "aria-label": "Back to the building", onclick: () => this.exitPlan() }, "←"),
				h("div", null, this.planTitle, this.planTag)),
			h("div", { class: "pe-x-controls" }, this.planChips,
				h("button", { type: "button", class: "pe-x-chip", onclick: () => this.exitPlan() }, "Back to building")));
		this.el.append(this.planBar);
		this.el.append(this.stage, this.gridEl, this.cine, this.bar, this.legend, this.hint, this.tooltip, this.panel);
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

	// ------------------------------------------------------------------ 3D (cinematic renderer)
	init3D() {
		const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
		renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, LOW ? 1.25 : 2));
		renderer.outputColorSpace = THREE.SRGBColorSpace;
		renderer.toneMapping = THREE.ACESFilmicToneMapping;
		renderer.shadowMap.enabled = !LOW;
		renderer.shadowMap.type = THREE.PCFShadowMap;
		this.renderer = renderer;
		this.stage.append(renderer.domElement);
		renderer.domElement.setAttribute("aria-label", "3D model of the project. Use the Grid view for keyboard access.");
		renderer.domElement.setAttribute("role", "img");

		this.scene = new THREE.Scene();
		this.camera = new THREE.PerspectiveCamera(32, 1, 1, 20000);
		this.hemi = new THREE.HemisphereLight(0xffffff, 0x222222, 1);
		this.sun = new THREE.DirectionalLight(0xffffff, 2);
		this.sun.castShadow = !LOW;
		this.scene.add(this.hemi, this.sun, this.sun.target);

		this.glow = [];      // materials whose brightness follows the time of day
		this.model = new THREE.Group();   // the units and their buildings (used to frame the camera)
		this.site = new THREE.Group();    // landscaping, roads, city backdrop
		this.scene.add(this.model, this.site);
		this.tex = facadeTextures();
		if (this.isTowers) this.buildTowers(); else this.buildPlots(this.data.project.type !== "Land");

		const box = new THREE.Box3().setFromObject(this.model);
		const size = box.getSize(new THREE.Vector3());
		const center = box.getCenter(new THREE.Vector3());
		const radius = Math.max(size.length() / 2, 14);
		this.radius = radius;
		this.buildSite(box, center, radius);

		const aspect = (this.stage.clientWidth || 1) / (this.stage.clientHeight || 1);
		const dist = (radius / Math.sin(THREE.MathUtils.degToRad(this.camera.fov / 2))) * 0.92 * Math.max(1, 0.85 / aspect);
		this.dist = dist;
		const target = new THREE.Vector3(center.x, this.isTowers ? center.y * 0.95 : 0, center.z);
		this.homeOffset = new THREE.Vector3(0.82, this.isTowers ? 0.2 : 0.42, 1.12).normalize().multiplyScalar(dist);
		this.camera.position.copy(target).add(this.homeOffset);

		// sky dome + image-based lighting from the same sky
		this.skyMat = new THREE.ShaderMaterial({
			side: THREE.BackSide, depthWrite: false, fog: false,
			uniforms: { top: { value: new THREE.Color() }, mid: { value: new THREE.Color() }, hor: { value: new THREE.Color() },
				sunDir: { value: new THREE.Vector3() }, sunCol: { value: new THREE.Color() } },
			vertexShader: "varying vec3 vDir; void main(){ vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
			fragmentShader: `uniform vec3 top; uniform vec3 mid; uniform vec3 hor; uniform vec3 sunDir; uniform vec3 sunCol; varying vec3 vDir;
				void main(){ vec3 d = normalize(vDir); float h = clamp(d.y, -0.15, 1.0);
					vec3 c = mix(hor, mid, smoothstep(0.0, 0.26, h)); c = mix(c, top, smoothstep(0.18, 0.8, h));
					c = mix(c, hor * 0.55, smoothstep(0.0, -0.12, h));
					float s = max(dot(d, normalize(sunDir)), 0.0);
					c += sunCol * (pow(s, 1400.0) * 1.8 + pow(s, 40.0) * 0.16 + pow(s, 6.0) * 0.08);
					gl_FragColor = vec4(c, 1.0); }`,
		});
		const dome = new THREE.Mesh(new THREE.SphereGeometry(dist * 9, 48, 24), this.skyMat);
		dome.position.copy(target);
		this.scene.add(dome);
		this.envScene = new THREE.Scene();
		this.envScene.add(new THREE.Mesh(new THREE.SphereGeometry(50, 32, 16), this.skyMat));
		this.pmrem = new THREE.PMREMGenerator(renderer);
		this.scene.fog = new THREE.Fog(0x000000, dist * 0.9, dist * 5.5);

		// sun shadows cover the model
		const sc = this.sun.shadow.camera;
		sc.left = sc.bottom = -radius * 1.7; sc.right = sc.top = radius * 1.7; sc.near = 1; sc.far = radius * 8;
		this.sun.shadow.mapSize.set(2048, 2048);
		this.sun.shadow.bias = -0.0004;
		this.sun.shadow.normalBias = 0.5;
		this.sun.target.position.copy(center);

		const controls = new THREE.OrbitControls(this.camera, renderer.domElement);
		controls.target.copy(target);
		controls.enableDamping = true;
		controls.dampingFactor = 0.07;
		controls.maxPolarAngle = Math.PI / 2 - 0.04;
		controls.minDistance = dist * 0.16;
		controls.maxDistance = dist * 2;
		controls.autoRotateSpeed = 0.4;
		this.controls = controls;
		this.goal = null;

		// film pipeline: HDR render → bloom → tone mapping → vignette + grain
		this.composer = new THREE.EffectComposer(renderer);
		this.renderPass = new THREE.RenderPass(this.scene, this.camera);
		this.composer.addPass(this.renderPass);
		this.bloom = new THREE.UnrealBloomPass(new THREE.Vector2(256, 256), 0.45, 0.5, 0.92);
		this.composer.addPass(this.bloom);
		this.composer.addPass(new THREE.OutputPass());
		this.film = new THREE.ShaderPass({
			uniforms: { tDiffuse: { value: null }, time: { value: 0 } },
			vertexShader: "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
			fragmentShader: `uniform sampler2D tDiffuse; uniform float time; varying vec2 vUv;
				void main(){ vec4 c = texture2D(tDiffuse, vUv); vec2 p = vUv - 0.5;
					float v = smoothstep(0.9, 0.3, length(p * vec2(1.0, 1.2)));
					c.rgb *= mix(0.5, 1.0, v);
					float n = fract(sin(dot(vUv * (time + 1.0), vec2(12.9898, 78.233))) * 43758.5453);
					c.rgb += (n - 0.5) * 0.028;
					gl_FragColor = c; }`,
		});
		this.composer.addPass(this.film);

		this.setTime(this.time, { refresh: false });

		this.raycaster = new THREE.Raycaster();
		this.pointer = new THREE.Vector2();
		const dom = renderer.domElement;
		let down = null;
		dom.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; controls.autoRotate = false; this.endIntro(); });
		dom.addEventListener("wheel", () => this.endIntro(), { passive: true });
		dom.addEventListener("pointermove", (e) => this.onHover(e));
		dom.addEventListener("pointerleave", () => this.setHover(null));
		dom.addEventListener("pointerup", (e) => {
			if (this.plan || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return;
			const code = this.pick(e);
			if (code) this.select(code, { focus: true }); else this.select(null);
		});

		new ResizeObserver(() => this.resize()).observe(this.stage);
		this.resize();
		this.visible = true;
		new IntersectionObserver((entries) => { this.visible = entries[0].isIntersecting; }).observe(this.el);

		const skipIntro = reduceMotion || new URLSearchParams(location.search).has("unit");
		if (skipIntro) controls.autoRotate = !reduceMotion && !new URLSearchParams(location.search).has("unit");
		else this.startIntro();

		const tick = (now) => {
			requestAnimationFrame(tick);
			if (!this.visible || this.state.view !== "3d" || document.hidden) return;
			if (this.plan) this.plan.controls.update();
			else if (this.intro) this.stepIntro(now);
			else {
				if (this.goal) {
					controls.target.lerp(this.goal, 0.1);
					if (controls.target.distanceTo(this.goal) < 0.05) this.goal = null;
				}
				controls.update();
			}
			this.film.uniforms.time.value = (now / 1000) % 10;
			this.composer.render();
		};
		requestAnimationFrame(tick);
	}

	startIntro() {
		this.intro = { t0: null, dur: 5200 };
		this.controls.enabled = false;
		this.el.classList.add("is-intro");
	}

	stepIntro(now) {
		const it = this.intro;
		it.frames = (it.frames || 0) + 1;
		if (it.frames < 3) { it.t0 = now; }  // start the clock after shaders have compiled
		const k = Math.min(1, (now - it.t0) / it.dur);
		const e = 1 - Math.pow(1 - k, 3);
		const off = this.homeOffset.clone().multiplyScalar(1 + (1 - e) * 1.25).applyAxisAngle(UP, (1 - e) * 1.5);
		off.y += (1 - e) * this.dist * 0.42;
		this.camera.position.copy(this.controls.target).add(off);
		this.camera.lookAt(this.controls.target);
		if (k > 0.72) this.el.classList.remove("is-intro");
		if (k >= 1) this.endIntro();
	}

	endIntro() {
		if (!this.intro) return;
		this.intro = null;
		this.controls.enabled = true;
		this.controls.autoRotate = !reduceMotion && !this.state.selected;
		this.el.classList.remove("is-intro");
	}

	resize() {
		const w = this.stage.clientWidth || 1, hgt = this.stage.clientHeight || 1;
		this.renderer.setSize(w, hgt, false);
		this.composer.setPixelRatio(this.renderer.getPixelRatio());
		this.composer.setSize(w, hgt);
		const open = !this.panel.hidden;
		for (const cam of [this.camera, this.plan?.camera].filter(Boolean)) {
			cam.aspect = w / hgt;
			// keep the model clear of the details panel: shift the view left on wide screens, up on phones
			if (open && w > 760) cam.setViewOffset(w, hgt, Math.min(200, w * 0.16), 0, w, hgt);
			else if (open) cam.setViewOffset(w, hgt, 0, hgt * 0.22, w, hgt);
			else cam.clearViewOffset();
			cam.updateProjectionMatrix();
		}
	}

	setTime(name, { refresh = true } = {}) {
		this.time = name;
		if (!this.renderer) return;
		const P = TIMES[name];
		const u = this.skyMat.uniforms;
		u.top.value.setHex(P.top); u.mid.value.setHex(P.mid); u.hor.value.setHex(P.hor);
		u.sunDir.value.set(...P.sunPos).normalize();
		u.sunCol.value.setHex(P.sun);
		this.sun.color.setHex(P.sun); this.sun.intensity = P.sunI;
		this.sun.position.copy(this.sun.target.position).add(u.sunDir.value.clone().multiplyScalar(this.radius * 4));
		this.hemi.color.setHex(P.hemiSky); this.hemi.groundColor.setHex(P.hemiGround); this.hemi.intensity = P.hemiI;
		this.scene.fog.color.setHex(P.fog);
		this.renderer.toneMappingExposure = P.exposure;
		if (this.isTowers) this.groundMat.color.setHex(name === "day" ? 0x6c7477 : 0x14171b);
		this.bloom.strength = P.bloom;
		for (const g of this.glow) {
			if (g.mat.emissive && g.emissive) g.mat.emissiveIntensity = g.base * P.glow;
			else g.mat.color.copy(g.color).multiplyScalar(Math.max(0.04, P.glow));
		}
		if (this.envTex) this.envTex.dispose();
		this.envTex = this.pmrem.fromScene(this.envScene, 0.03).texture;
		this.scene.environment = this.envTex;
		this.scene.environmentIntensity = P.env;
		this.timeBtns?.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.time === name)));
		if (refresh) this.refreshAll();
	}

	// ---- scene helpers
	box(w, hgt, d, mat, x, y, z, { cast = true, recv = true, parent = null, code = null } = {}) {
		const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, hgt, d), mat);
		mesh.position.set(x, y, z);
		mesh.castShadow = cast; mesh.receiveShadow = recv;
		if (code) { mesh.userData.code = code; this.pickables.push(mesh); }
		(parent || this.model).add(mesh);
		return mesh;
	}

	glowMat(hex, strength = 2.4) {
		const color = new THREE.Color(hex).multiplyScalar(strength);
		const mat = new THREE.MeshBasicMaterial({ color: color.clone() });
		this.glow.push({ mat, color });
		return mat;
	}

	unitObj(u, pos, size) {
		const obj = {
			pos, size, match: true, rand: hash(u.code), extras: [],
			strip: new THREE.MeshBasicMaterial({ color: 0x000000 }),
		};
		this.objs.set(u.code, obj);
		return obj;
	}

	trees(points, scale = 1) {
		if (!points.length) return;
		const trunk = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.22, 0.32, 3, 6), new THREE.MeshStandardMaterial({ color: 0x3a2a1e, roughness: 1 }), points.length);
		const crown = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(2.1, 1), new THREE.MeshStandardMaterial({ color: 0x2f6b47, roughness: 0.85, flatShading: true }), points.length);
		const m = new THREE.Object3D();
		points.forEach(([x, z], i) => {
			const k = scale * (0.8 + hash(`t${x}${z}`) * 0.6);
			m.position.set(x, 1.5 * k, z); m.scale.set(k, k, k); m.rotation.set(0, 0, 0); m.updateMatrix(); trunk.setMatrixAt(i, m.matrix);
			m.position.set(x, 4.3 * k, z); m.scale.set(k, k * 1.15, k); m.rotation.y = i; m.updateMatrix(); crown.setMatrixAt(i, m.matrix);
		});
		trunk.castShadow = crown.castShadow = true;
		this.site.add(trunk, crown);
	}

	lamps(points) {
		if (!points.length) return;
		const pole = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.07, 0.09, 4.2, 5), new THREE.MeshStandardMaterial({ color: 0x1b1b1d, metalness: 0.6, roughness: 0.4 }), points.length);
		const bulb = new THREE.InstancedMesh(new THREE.SphereGeometry(0.34, 10, 8), this.glowMat(0xffc27a, 3), points.length);
		const m = new THREE.Object3D();
		points.forEach(([x, z], i) => {
			m.position.set(x, 2.1, z); m.updateMatrix(); pole.setMatrixAt(i, m.matrix);
			m.position.set(x, 4.3, z); m.updateMatrix(); bulb.setMatrixAt(i, m.matrix);
		});
		this.site.add(pole, bulb);
	}

	static label(text) {
		const canvas = document.createElement("canvas");
		canvas.width = 512; canvas.height = 128;
		const ctx = canvas.getContext("2d");
		ctx.font = '600 58px "Cormorant Garamond", Georgia, serif';
		ctx.textAlign = "center"; ctx.textBaseline = "middle";
		const tw = Math.min(480, ctx.measureText(text).width + 56);
		ctx.fillStyle = "rgba(12,10,9,.62)";
		ctx.beginPath(); ctx.roundRect(256 - tw / 2, 14, tw, 100, 50); ctx.fill();
		ctx.strokeStyle = "rgba(212,168,75,.7)"; ctx.lineWidth = 2; ctx.stroke();
		ctx.fillStyle = "#f6e3b4";
		ctx.fillText(text, 256, 64);
		const tex = new THREE.CanvasTexture(canvas);
		tex.colorSpace = THREE.SRGBColorSpace;
		const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false, fog: false }));
		sprite.scale.set(22, 5.5, 1);
		return sprite;
	}

	// ---- apartments: glass towers with slabs, balconies, lit windows and status light strips
	buildTowers() {
		const FH = 3.3, SLAB = 0.28, D = 9, CORE = 3, POD = 5.4, BAL = 1.4;
		const UH = FH - SLAB;
		const concrete = new THREE.MeshStandardMaterial({ color: 0xe6e1d8, roughness: 0.85 });
		const stone = new THREE.MeshStandardMaterial({ color: 0x4a4541, roughness: 0.9 });
		const coreMat = new THREE.MeshStandardMaterial({ color: 0x2b2927, roughness: 0.7 });
		const metal = new THREE.MeshStandardMaterial({ color: 0x1a1a1c, metalness: 0.7, roughness: 0.35 });
		const lawn = new THREE.MeshStandardMaterial({ color: 0x3f7a4a, roughness: 1 });
		const lobby = new THREE.MeshStandardMaterial({ map: this.tex.base, emissiveMap: this.tex.lit[0], metalness: 0.5, roughness: 0.2, emissive: 0xffc98a, emissiveIntensity: 1 });
		this.glow.push({ mat: lobby, emissive: true, base: 1.1 });
		const gold = this.glowMat(0xd4a84b, 2.2);
		const water = new THREE.MeshStandardMaterial({ color: 0x1fb6c9, roughness: 0.08, metalness: 0.2, emissive: 0x18c5d8, emissiveIntensity: 1 });
		this.glow.push({ mat: water, emissive: true, base: 0.45 });
		this.water = water;
		const area = (u) => u.super_area || u.carpet_area || 1;
		const depth = 2 * D + CORE;
		let cursor = 0;
		const buildings = [...groupBy(this.data.units, (u) => u.building || "Main")];
		for (const [bname, list] of buildings) {
			const perFloor = groupBy(list, (u) => u.floor || 1);
			const floors = [...perFloor.keys()].sort((a, b) => a - b);
			const maxRow = Math.max(...floors.map((f) => Math.ceil(perFloor.get(f).length / 2)));
			const W = Math.max(16, maxRow * 7.5);
			const cx = cursor + W / 2;
			const base0 = POD + 0.3;
			// podium with glowing glass lobby and a garden deck
			this.box(W + 12, POD, depth + 12, stone, cx, POD / 2, 0);
			const lg = new THREE.BoxGeometry(W + 12.3, 2.9, depth + 12.3);
			const luv = lg.attributes.uv, lrep = Math.round((W + 12) / 3.4) / 4;
			for (let i = 0; i < luv.count; i++) luv.setX(i, luv.getX(i) * lrep);
			const lm = new THREE.Mesh(lg, lobby);
			lm.position.set(cx, 1.75, 0);
			this.model.add(lm);
			this.box(W + 13, 0.3, depth + 13, concrete, cx, POD + 0.15, 0);
			this.box(W + 10, 0.2, 3.4, lawn, cx, POD + 0.4, depth / 2 + 3.8, { cast: false });
			this.box(W + 10, 0.2, 3.4, lawn, cx, POD + 0.4, -depth / 2 - 3.8, { cast: false });

			floors.forEach((f, fi) => {
				const base = base0 + fi * FH;
				this.box(W + 0.6, SLAB, depth + 0.6, concrete, cx, base + SLAB / 2, 0);
				const us = perFloor.get(f);
				const half = Math.ceil(us.length / 2);
				[us.slice(0, half), us.slice(half)].forEach((row, ri) => {
					const sgn = ri ? -1 : 1;
					const total = row.reduce((s, u) => s + area(u), 0);
					let x = -W / 2;
					for (const u of row) {
						const w = (W * area(u)) / total;
						const ux = cx + x + w / 2, uy = base + SLAB + UH / 2, uz = sgn * (CORE / 2 + D / 2);
						const obj = this.unitObj(u, new THREE.Vector3(ux, uy, uz), [w - 0.25, UH, D - 0.1]);
						obj.facade = true;
						obj.mat = new THREE.MeshStandardMaterial({
							map: this.tex.base, emissiveMap: this.tex.lit[Math.floor(obj.rand * 97) % this.tex.lit.length],
							emissive: 0xffc98a, metalness: 0.55, roughness: 0.2, envMapIntensity: 1.25,
						});
						const geo = new THREE.BoxGeometry(w - 0.25, UH, D - 0.1);
						const uv = geo.attributes.uv, rep = Math.max(1, Math.round(w / 3.4)) / 4;
						for (let i = 0; i < uv.count; i++) uv.setX(i, uv.getX(i) * rep + obj.rand);
						const mesh = new THREE.Mesh(geo, obj.mat);
						mesh.position.copy(obj.pos); mesh.castShadow = mesh.receiveShadow = true;
						mesh.userData.code = u.code;
						this.model.add(mesh); this.pickables.push(mesh);
						// balcony slab, rail and the status light strip on its edge
						const bz = sgn * (CORE / 2 + D + BAL / 2);
						obj.extras.push(
							this.box(w - 0.7, 0.16, BAL, concrete, ux, base + SLAB - 0.08, bz, { code: u.code }),
							this.box(w - 0.7, 0.07, 0.07, metal, ux, base + SLAB + 1.05, sgn * (CORE / 2 + D + BAL - 0.05), { cast: false }),
							this.box(w - 0.9, 0.12, 0.12, obj.strip, ux, base + SLAB - 0.2, sgn * (CORE / 2 + D + BAL), { cast: false }),
						);
						x += w;
					}
				});
			});
			const top = base0 + floors.length * FH;
			this.box(W - 0.4, top - POD + 2.2, CORE - 0.2, coreMat, cx, POD + (top - POD + 2.2) / 2, 0);
			this.box(W + 1.4, 0.5, depth + 1.4, concrete, cx, top + 0.25, 0);
			// roof: gold light crown, sky garden and pool
			const ry = top + 0.95;
			this.box(W + 1.4, 0.16, 0.16, gold, cx, ry, depth / 2 + 0.62, { cast: false });
			this.box(W + 1.4, 0.16, 0.16, gold, cx, ry, -depth / 2 - 0.62, { cast: false });
			this.box(0.16, 0.16, depth + 1.4, gold, cx + W / 2 + 0.62, ry, 0, { cast: false });
			this.box(0.16, 0.16, depth + 1.4, gold, cx - W / 2 - 0.62, ry, 0, { cast: false });
			this.box(W * 0.42, 0.25, D * 0.7, lawn, cx - W * 0.24, top + 0.62, D * 0.55, { cast: false });
			this.box(W * 0.36, 0.2, D * 0.5, water, cx + W * 0.24, top + 0.6, D * 0.55, { cast: false });
			const tag = Explorer.label(buildings.length > 1 || bname !== "Main" ? bname : this.data.project.title);
			tag.position.set(cx, top + 7, 0);
			this.model.add(tag);
			cursor += W + 22;
		}
	}

	// ---- land plots and houses
	buildPlots(withHouses) {
		const units = this.data.units;
		const cols = Math.max(2, Math.ceil(Math.sqrt(units.length * 1.8)));
		const TW = withHouses ? 12 : 8, TD = withHouses ? 15 : 11, GAP = 0.5, ROAD = 7;
		const roof = new THREE.MeshStandardMaterial({ color: 0x8f4f37, roughness: 0.75 });
		const lawn = new THREE.MeshStandardMaterial({ color: 0x41784a, roughness: 1 });
		const drive = new THREE.MeshStandardMaterial({ color: 0x8b857c, roughness: 0.9 });
		const asphalt = new THREE.MeshStandardMaterial({ color: 0x1d1f22, roughness: 0.55, metalness: 0.1 });
		const dash = this.glowMat(0xf2efe6, 0.9);
		const rows = Math.ceil(units.length / cols);
		const zOf = (r) => r * (TD + GAP) + Math.floor((r + 1) / 2) * ROAD;
		const spanX = cols * (TW + GAP);
		const lampPts = [], treePts = [];
		units.forEach((u, i) => {
			const r = Math.floor(i / cols), c = i % cols;
			const x = (c - (cols - 1) / 2) * (TW + GAP), z = zOf(r);
			const face = r % 2 ? 1 : -1; // houses face the road
			const obj = this.unitObj(u, new THREE.Vector3(x, withHouses ? 2.5 : 0.3, z), withHouses ? [7.4, 5.2, 8.4] : [TW, 0.7, TD]);
			if (!withHouses) {
				obj.baseColor = 0x4b8a55;
				obj.mat = new THREE.MeshStandardMaterial({ color: obj.baseColor, roughness: 1 });
				this.box(TW, 0.5, TD, obj.mat, x, 0.25, z, { code: u.code });
				if (hash(u.code + "t") > 0.55) treePts.push([x + (hash(u.code) - 0.5) * TW * 0.5, z + (hash(u.code + "z") - 0.5) * TD * 0.5]);
			} else {
				this.box(TW, 0.3, TD, lawn, x, 0.15, z, { code: u.code });
				obj.baseColor = 0xefe9df;
				obj.mat = new THREE.MeshStandardMaterial({ color: obj.baseColor, roughness: 0.8 });
				obj.win = new THREE.MeshBasicMaterial({ color: 0x000000 });
				this.box(7, 3.4, 8, obj.mat, x, 2, z, { code: u.code });
				this.box(4.6, 2.6, 5.4, obj.mat, x + 0.6, 5, z - face * 0.8, { code: u.code });
				const hip = (rad, hgt, px, py, pz, sz) => {
					const cone = new THREE.Mesh(new THREE.ConeGeometry(rad, hgt, 4), roof);
					cone.position.set(px, py, pz); cone.rotation.y = Math.PI / 4; cone.scale.set(1, 1, sz);
					cone.castShadow = true; cone.userData.code = u.code;
					this.model.add(cone); this.pickables.push(cone);
				};
				hip(4.1, 1.6, x + 0.6, 7.1, z - face * 0.8, 1.15);
				this.box(7.5, 0.18, 8.5, roof, x, 3.8, z, { code: u.code });
				for (const wx of [-2.1, 0.3, 2.4]) {
					obj.extras.push(this.box(1.3, 1.5, 0.08, obj.win, x + wx, 2.2, z + face * 4.02, { cast: false }));
				}
				obj.extras.push(this.box(2.6, 1.3, 0.08, obj.win, x + 0.6, 5.1, z - face * 0.8 + face * 2.72, { cast: false }));
				this.box(2.6, 0.06, 3.4, drive, x - 2.6, 0.33, z + face * (TD / 2 - 1.7), { cast: false });
				treePts.push([x + TW / 2 - 1.6, z - face * (TD / 2 - 2)]);
			}
			// glowing status frame around the lot
			const fy = withHouses ? 0.38 : 0.56, t = 0.14;
			obj.extras.push(
				this.box(TW - 0.3, t, t, obj.strip, x, fy, z + TD / 2 - 0.2, { cast: false }),
				this.box(TW - 0.3, t, t, obj.strip, x, fy, z - TD / 2 + 0.2, { cast: false }),
				this.box(t, t, TD - 0.3, obj.strip, x + TW / 2 - 0.2, fy, z, { cast: false }),
				this.box(t, t, TD - 0.3, obj.strip, x - TW / 2 + 0.2, fy, z, { cast: false }),
			);
		});
		// internal roads between every pair of rows, with lane dashes and street lamps
		for (let r = 0; r < rows; r += 2) {
			const z = zOf(r) - TD / 2 - GAP / 2 - ROAD / 2;
			this.box(spanX + 16, 0.12, ROAD - 0.6, asphalt, 0, 0.06, z, { parent: this.site, cast: false });
			for (let x = -spanX / 2; x < spanX / 2; x += 5) this.box(2, 0.02, 0.16, dash, x, 0.14, z, { parent: this.site, cast: false, recv: false });
			for (let x = -spanX / 2; x <= spanX / 2; x += 18) lampPts.push([x, z + (ROAD / 2 - 0.5)]);
		}
		this.plotExtent = { spanX, z0: zOf(0) - TD / 2 - ROAD, z1: zOf(rows - 1) + TD / 2 + 2 };
		this.box(ROAD - 0.6, 0.12, this.plotExtent.z1 - this.plotExtent.z0 + 10, asphalt, -spanX / 2 - ROAD / 2 - 1, 0.06, (this.plotExtent.z0 + this.plotExtent.z1) / 2, { parent: this.site, cast: false });
		this.trees(treePts, withHouses ? 0.8 : 0.7);
		this.lamps(lampPts);
	}

	// ---- landscaping, water, roads and a city backdrop
	buildSite(box, center, radius) {
		const ground = new THREE.Mesh(new THREE.CircleGeometry(radius * 60, 72),
			new THREE.MeshStandardMaterial({ color: this.isTowers ? 0x14171b : 0x2c4a33, roughness: this.isTowers ? 0.42 : 1, metalness: this.isTowers ? 0.25 : 0 }));
		ground.rotation.x = -Math.PI / 2; ground.position.set(center.x, -0.05, center.z); ground.receiveShadow = true;
		this.groundMat = ground.material;
		this.site.add(ground);
		const sx = box.max.x - box.min.x, sz = box.max.z - box.min.z;
		const treePts = [], lampPts = [];
		if (this.isTowers) {
			const plaza = new THREE.MeshStandardMaterial({ color: 0x9a9289, roughness: 0.75 });
			const lawn = new THREE.MeshStandardMaterial({ color: 0x356f43, roughness: 1 });
			const asphalt = new THREE.MeshStandardMaterial({ color: 0x1a1c1f, roughness: 0.4, metalness: 0.2 });
			const dash = this.glowMat(0xf2efe6, 0.9);
			const PW = sx + 70, PD = sz + 78;
			this.box(PW, 0.2, PD, plaza, center.x, 0.1, center.z, { parent: this.site, cast: false });
			const fz = box.max.z + 14, bz = box.min.z - 14;
			this.box(PW - 16, 0.16, 12, lawn, center.x, 0.28, fz + 12, { parent: this.site, cast: false });
			this.box(PW - 16, 0.16, 14, lawn, center.x, 0.28, bz - 6, { parent: this.site, cast: false });
			this.box(Math.min(sx * 0.6, 60), 0.14, 7, this.water, center.x, 0.36, fz, { parent: this.site, cast: false });
			for (let x = -PW / 2 + 8; x <= PW / 2 - 8; x += 9) {
				treePts.push([center.x + x, fz + 12 + (hash(`f${x}`) - 0.5) * 6], [center.x + x + 4, bz - 6 + (hash(`b${x}`) - 0.5) * 8]);
				if (Math.round(x) % 2 === 0) lampPts.push([center.x + x, fz + 5.5]);
			}
			for (let z = bz; z <= fz; z += 10) treePts.push([box.min.x - 18, z], [box.max.x + 18, z]);
			const rz = center.z + PD / 2 + 9;
			this.box(radius * 30, 0.1, 12, asphalt, center.x, 0.02, rz, { parent: this.site, cast: false });
			for (let x = -radius * 6; x < radius * 6; x += 7) this.box(3, 0.02, 0.2, dash, center.x + x, 0.09, rz, { parent: this.site, cast: false, recv: false });
			for (let x = -PW / 2; x <= PW / 2; x += 22) lampPts.push([center.x + x, rz - 7]);
		} else {
			const e = this.plotExtent;
			for (let x = -e.spanX / 2 - 14; x <= e.spanX / 2 + 10; x += 8) treePts.push([x, e.z0 - 5 - hash(`a${x}`) * 5], [x + 3, e.z1 + 6 + hash(`c${x}`) * 6]);
			for (let z = e.z0; z <= e.z1; z += 9) treePts.push([e.spanX / 2 + 8 + hash(`e${z}`) * 5, z]);
		}
		this.trees(treePts);
		this.lamps(lampPts);

		// city backdrop: instanced blocks with lit windows, fading into the haze
		const n = LOW ? 70 : 150;
		const cityMat = new THREE.MeshStandardMaterial({ color: 0x151a26, roughness: 0.8, emissive: 0xffc98a, emissiveMap: this.tex.city, emissiveIntensity: 1 });
		this.glow.push({ mat: cityMat, emissive: true, base: 0.5, city: true });
		const city = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), cityMat, n);
		const m = new THREE.Object3D();
		const maxH = this.isTowers ? 46 : 16;
		for (let i = 0; i < n; i++) {
			const ang = hash(`ca${i}`) * Math.PI * 2;
			const rad = radius * (this.isTowers ? 4.6 : 5) + hash(`cr${i}`) * radius * 8;
			const hgt = 7 + Math.pow(hash(`ch${i}`), 2.2) * maxH;
			m.position.set(center.x + Math.cos(ang) * rad, hgt / 2, center.z + Math.sin(ang) * rad);
			m.scale.set(12 + hash(`cw${i}`) * 16, hgt, 12 + hash(`cd${i}`) * 16);
			m.rotation.y = hash(`cy${i}`) * 0.6;
			m.updateMatrix(); city.setMatrixAt(i, m.matrix);
		}
		this.site.add(city);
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
		if (e.pointerType === "touch" || this.plan) return;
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
			const P = TIMES[this.time];
			const lit = obj.rand < P.lit;
			const m = obj.mat;
			obj.match = match;
			let ei = 0;
			if (this.state.tint) {
				m.color.setHex(obj.facade ? TINT[u.status] : COLORS[u.status]);
				m.emissive.setHex(COLORS[u.status]);
				ei = u.status === "available" ? (obj.facade ? 1.3 : 0.35) : u.status === "reserved" ? (obj.facade ? 1.1 : 0.3) : 0.03;
			} else {
				m.color.setHex(obj.baseColor || 0xffffff);
				m.emissive.setHex(obj.facade ? 0xffc98a : 0x000000);
				ei = obj.facade && lit ? P.litI : 0;
			}
			if (selected) { m.emissive.setHex(GOLD); ei = obj.facade ? 2.6 : 0.6; }
			else if (hover) { if (!ei) m.emissive.setHex(obj.facade ? 0xffe2b8 : 0xffffff); ei += obj.facade ? 0.9 : 0.18; }
			m.emissiveIntensity = ei;
			m.transparent = !match;
			m.opacity = match ? 1 : 0.05;
			m.depthWrite = match;
			m.needsUpdate = true;
			obj.strip.color.copy(selected ? GOLD_HDR : STRIP[u.status]);
			if (obj.win) obj.win.color.set(lit || selected ? 0xffc27a : 0x10151c).multiplyScalar(lit || selected ? P.litI * 1.4 : 1);
			for (const extra of obj.extras) extra.visible = match;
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
		this.showHalo(code);
		if (prev) this.applyState(prev);
		if (code) this.applyState(code);
		const url = new URL(location.href);
		if (code) url.searchParams.set("unit", code); else url.searchParams.delete("unit");
		history.replaceState(null, "", url);
		if (!code) { this.exitPlan(); this.setPanelOpen(false); return; }
		if (focus && this.controls && this.objs.has(code)) {
			this.endIntro();
			this.controls.autoRotate = false;
			const target = this.objs.get(code).pos.clone();
			if (reduceMotion) this.controls.target.copy(target); else this.goal = target;
		}
		const u = this.units.get(code);
		this.setPanelOpen(true);
		if (this.plan) this.enterPlan(code);                    // already in plan view: follow the selection
		else if (focus && u.status === "available") this.enterPlan(code);
		this.renderPanel(code);
	}

	// ------------------------------------------------------------------ 3D floor plan of a unit
	enterPlan(code) {
		const u = this.units.get(code), p = this.products.get(u.product);
		if (!this.renderer || !p?.plan) { if (this.plan) this.exitPlan(); return; }
		this.endIntro();
		if (!this.plan || this.plan.product !== p.name) {
			this.plan?.controls.dispose();
			this.plan = this.buildPlan(p);
		}
		this.controls.enabled = false;
		this.renderPass.scene = this.plan.scene;
		this.renderPass.camera = this.plan.camera;
		this.bloom.strength = 0.12;
		this.renderer.toneMappingExposure = 1.05;
		this.el.classList.add("is-plan");
		this.bar.hidden = true; this.planBar.hidden = false; this.hint.hidden = true; this.tooltip.hidden = true;
		this.planTitle.textContent = `${u.code} · ${p.title}`;
		this.planTag.replaceChildren(h("i", { "aria-hidden": "true" }),
			p.plan.generated ? "Indicative layout · final plan to follow" : "3D floor plan");
		const others = this.data.units.filter((x) => x.product === p.name && x.status === "available").slice(0, 8);
		this.planChips.replaceChildren(...others.map((x) => h("button", {
			type: "button", class: "pe-x-chip", "aria-pressed": String(x.code === code),
			onclick: () => this.select(x.code),
		}, h("span", { class: "pe-x-dot", "data-status": "available" }), x.floor ? `${x.code} · F${x.floor}` : x.code)));
		this.resize();
	}

	exitPlan() {
		if (!this.plan) return;
		this.plan.controls.dispose();
		this.plan = null;
		this.renderPass.scene = this.scene;
		this.renderPass.camera = this.camera;
		this.controls.enabled = true;
		this.el.classList.remove("is-plan");
		this.bar.hidden = false; this.planBar.hidden = true; this.hint.hidden = false;
		this.setTime(this.time, { refresh: false });
		this.resize();
		if (this.state.selected) this.renderPanel(this.state.selected);
	}

	buildPlan(product) {
		const plan = product.plan, WH = 1.45, T = 0.12;
		const scene = new THREE.Scene();
		scene.background = new THREE.Color(0x16130f);
		scene.add(new THREE.HemisphereLight(0xffffff, 0x8a7a68, 1.5));
		const key = new THREE.DirectionalLight(0xfff1dc, 1.5);
		key.position.set(plan.w * 0.45, 16, plan.d * 0.6);
		key.castShadow = !LOW;
		key.shadow.mapSize.set(2048, 2048);
		const sc = key.shadow.camera, ext = Math.max(plan.w, plan.d) * 1.2;
		sc.left = sc.bottom = -ext; sc.right = sc.top = ext; sc.far = 60;
		key.shadow.bias = -0.0005; key.shadow.normalBias = 0.05;
		scene.add(key);
		const g = new THREE.Group();
		g.position.set(-plan.w / 2, 0, -plan.d / 2);  // plan x → world x, plan y → world z
		scene.add(g);
		const M = (color, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.75, ...extra });
		const mats = {
			wall: M(0xf4f1ec), cap: M(0x2b2826), slab: M(0x2b2826), white: M(0xffffff, { roughness: 0.4 }),
			wood: M(0xc49a6c), tile: M(0xdcd8d1, { roughness: 0.35 }), bathTile: M(0xc7d3d8, { roughness: 0.3 }), deck: M(0x8a735c),
			fabric: M(0x3f5c7a), fabric2: M(0x9c6b4a), dark: M(0x5a4a3c, { roughness: 0.6 }), green: M(0x3f7a4a), rug: M(0xe7dccb),
			glass: new THREE.MeshStandardMaterial({ color: 0x9fd0e6, transparent: true, opacity: 0.35, roughness: 0.05, metalness: 0.3 }),
			rail: M(0x1a1a1c, { metalness: 0.6, roughness: 0.4 }),
		};
		const FLOOR = { living: mats.wood, bedroom: mats.wood, hall: mats.wood, foyer: mats.tile, kitchen: mats.tile, utility: mats.tile, bath: mats.bathTile, balcony: mats.deck };
		const add = (w, hgt, d, mat, x, y, z, cast = true) => {
			const m = new THREE.Mesh(new THREE.BoxGeometry(w, hgt, d), mat);
			m.position.set(x, y, z); m.castShadow = cast; m.receiveShadow = true; g.add(m);
			return m;
		};
		add(plan.w + 0.5, 0.25, plan.d + 0.5, mats.slab, plan.w / 2, -0.13, plan.d / 2, false);

		// floors, furniture and labels
		for (const r of plan.rooms) {
			const cx = r.x + r.w / 2, cz = r.y + r.d / 2;
			add(r.w, 0.06, r.d, FLOOR[r.type] || mats.wood, cx, 0.03, cz, false);
			if (r.type === "bedroom") {
				const bw = Math.min(1.8, r.w - 1), bz = r.y + r.d - 1.25;
				add(bw, 0.45, 2.05, mats.white, cx, 0.3, bz);
				add(bw, 0.5, 0.75, mats.fabric, cx, 0.34, bz - 0.55);
				add(bw + 0.1, 1.0, 0.1, mats.fabric2, cx, 0.55, r.y + r.d - 0.2);
				add(bw * 0.35, 0.16, 0.4, mats.white, cx - bw * 0.25, 0.6, bz + 0.72); add(bw * 0.35, 0.16, 0.4, mats.white, cx + bw * 0.25, 0.6, bz + 0.72);
				if (r.w > 3) add(0.6, 1.4, Math.min(1.8, r.d * 0.4), mats.dark, r.x + 0.4, 1.08, r.y + 0.25 + Math.min(1.8, r.d * 0.4) / 2).position.y = 0.73;
			} else if (r.type === "living") {
				const sw = Math.min(2.6, r.w - 1.2), sz = r.y + r.d * 0.62;
				add(sw + 1.2, 0.02, 2.6, mats.rug, cx, 0.07, sz - 0.9, false);
				add(sw, 0.42, 0.9, mats.fabric, cx, 0.27, sz);
				add(sw, 0.5, 0.25, mats.fabric, cx, 0.6, sz + 0.33);
				add(1.1, 0.3, 0.6, mats.dark, cx, 0.2, sz - 1.1);
				add(Math.min(2, sw), 0.45, 0.35, mats.dark, cx, 0.28, sz - 2.3);
				add(Math.min(1.6, sw * 0.8), 0.75, 0.06, mats.dark, cx, 1.1, sz - 2.3);
				if (r.d > 5) { add(1.5, 0.06, 0.9, mats.dark, r.x + r.w * 0.3, 0.75, r.y + 1.1); add(0.08, 0.72, 0.08, mats.dark, r.x + r.w * 0.3, 0.36, r.y + 1.1); }
				add(0.4, 0.5, 0.4, mats.dark, r.x + r.w - 0.5, 0.3, r.y + r.d - 0.5); add(0.7, 0.9, 0.7, mats.green, r.x + r.w - 0.5, 1.0, r.y + r.d - 0.5);
			} else if (r.type === "kitchen") {
				add(r.w - 0.2, 0.9, 0.6, mats.white, cx, 0.48, r.y + 0.42);
				add(r.w - 0.2, 0.04, 0.64, mats.dark, cx, 0.95, r.y + 0.42);
				add(0.65, 1.4, 0.62, mats.dark, r.x + r.w - 0.45, 0.73, r.y + 0.42);
				if (r.w > 2.4 && r.d > 2.6) { add(r.w * 0.5, 0.9, 0.7, mats.fabric2, cx - 0.2, 0.48, r.y + r.d - 0.9); add(r.w * 0.5 + 0.1, 0.04, 0.8, mats.white, cx - 0.2, 0.95, r.y + r.d - 0.9); }
			} else if (r.type === "bath") {
				add(Math.min(0.9, r.w - 0.3), 0.08, 0.9, mats.white, r.x + 0.6, 0.1, r.y + 0.6, false);
				add(Math.min(0.9, r.w - 0.3), 1.35, 0.04, mats.glass, r.x + 0.6, 0.72, r.y + 1.07, false);
				add(0.9, 0.8, 0.45, mats.white, r.x + r.w - 0.65, 0.43, r.y + 0.38);
				add(0.4, 0.42, 0.6, mats.white, r.x + r.w - 0.4, 0.24, r.y + r.d - 0.6);
			} else if (r.type === "balcony") {
				add(0.5, 0.45, 0.5, mats.fabric2, r.x + 0.8, 0.28, cz); add(0.5, 0.45, 0.5, mats.fabric2, r.x + 1.9, 0.28, cz);
				add(0.5, 0.5, 0.5, mats.dark, r.x + r.w - 0.5, 0.3, cz); add(0.8, 0.9, 0.8, mats.green, r.x + r.w - 0.5, 1.0, cz);
				add(r.w, 0.06, 0.06, mats.rail, cx, 1.05, r.y + r.d); add(r.w, 0.9, 0.03, mats.glass, cx, 0.55, r.y + r.d, false);
				add(0.06, 0.06, r.d, mats.rail, r.x, 1.05, cz); add(0.06, 0.06, r.d, mats.rail, r.x + r.w, 1.05, cz);
			} else if (r.type === "utility" && r.w > 0.9) {
				add(Math.min(0.6, r.w - 0.2), 0.85, 0.6, mats.white, cx, 0.45, r.y + 0.42);
			}
			if (r.w > 1.3 && r.d > 1.0) {
				const tag = planLabel(r.name, `${r.w.toFixed(1)} × ${r.d.toFixed(1)} m`);
				tag.position.set(cx, WH + 0.25, cz);
				g.add(tag);
			}
		}

		// walls: union of every room edge, minus doors and windows
		const lines = { h: new Map(), v: new Map() };
		const push = (axis, at, a, b) => {
			const k = at.toFixed(2);
			if (!lines[axis].has(k)) lines[axis].set(k, []);
			lines[axis].get(k).push([a, b]);
		};
		for (const r of plan.rooms) {
			if (r.type === "balcony") continue;
			push("h", r.y, r.x, r.x + r.w); push("h", r.y + r.d, r.x, r.x + r.w);
			push("v", r.x, r.y, r.y + r.d); push("v", r.x + r.w, r.y, r.y + r.d);
		}
		const cut = (ivs, a, b) => ivs.flatMap(([s0, e0]) => (b <= s0 || a >= e0 ? [[s0, e0]] : [[s0, a], [b, e0]].filter(([p, q]) => q - p > 0.02)));
		const wallSeg = (axis, at, a, b, y0, hgt, mat) => {
			const len = b - a, mid = (a + b) / 2;
			if (axis === "h") add(len + T, hgt, T, mat, mid, y0 + hgt / 2, at); else add(T, hgt, len + T, mat, at, y0 + hgt / 2, mid);
		};
		for (const axis of ["h", "v"]) {
			for (const [k, raw] of lines[axis]) {
				const at = parseFloat(k);
				let ivs = [];
				for (const [a, b] of raw.sort((p, q) => p[0] - q[0])) {
					const last = ivs[ivs.length - 1];
					if (last && a <= last[1] + 0.01) last[1] = Math.max(last[1], b); else ivs.push([a, b]);
				}
				const on = (list) => list.filter((o) => o.axis === axis && Math.abs((axis === "h" ? o.y : o.x) - at) < 0.02)
					.map((o) => { const a = axis === "h" ? o.x : o.y; return [a, a + o.len]; });
				for (const [a, b] of [...on(plan.doors), ...on(plan.windows)]) ivs = cut(ivs, a, b);
				for (const [a, b] of ivs) { wallSeg(axis, at, a, b, 0, WH, mats.wall); wallSeg(axis, at, a, b, WH, 0.03, mats.cap); }
				for (const [a, b] of on(plan.windows)) {
					wallSeg(axis, at, a, b, 0, 0.85, mats.wall);
					const len = b - a, mid = (a + b) / 2;
					if (axis === "h") add(len, WH - 0.85, 0.04, mats.glass, mid, 0.85 + (WH - 0.85) / 2, at, false);
					else add(0.04, WH - 0.85, len, mats.glass, at, 0.85 + (WH - 0.85) / 2, mid, false);
				}
			}
		}

		const camera = new THREE.PerspectiveCamera(36, this.camera.aspect, 0.1, 500);
		const span = Math.max(plan.w, plan.d + 1.5);
		const aspect = (this.stage.clientWidth || 1) / (this.stage.clientHeight || 1);
		const k = Math.max(1, 1.3 / aspect);
		camera.position.set(span * 0.3, span * 1.5 * k, span * 1.3 * k);
		const controls = new THREE.OrbitControls(camera, this.renderer.domElement);
		controls.target.set(0, 0.3, 0.75);
		controls.enableDamping = true;
		controls.maxPolarAngle = Math.PI / 2 - 0.12;
		controls.minDistance = span * 0.5; controls.maxDistance = span * 3.2;
		controls.autoRotate = !reduceMotion; controls.autoRotateSpeed = 0.5;
		this.renderer.domElement.addEventListener("pointerdown", () => { controls.autoRotate = false; }, { once: true });
		controls.update();
		return { scene, camera, controls, product: product.name };
	}

	showHalo(code) {
		if (!this.scene) return;
		if (this.halo) {
			this.scene.remove(this.halo);
			this.halo.traverse((o) => o.geometry?.dispose());
			this.halo = null;
		}
		const obj = code && this.objs.get(code);
		if (!obj) return;
		const [w, hgt, d] = obj.size;
		const geo = new THREE.BoxGeometry(w + 0.5, hgt + 0.3, d + 3.4);
		this.haloMat ??= new THREE.MeshBasicMaterial({ color: GOLD_HDR.clone().multiplyScalar(0.5), transparent: true, opacity: 0.22, depthWrite: false });
		this.haloLine ??= new THREE.LineBasicMaterial({ color: GOLD_HDR });
		this.halo = new THREE.Mesh(geo, this.haloMat);
		this.halo.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), this.haloLine));
		this.halo.position.copy(obj.pos);
		this.scene.add(this.halo);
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
		const layoutBtn = p.plan && this.renderer && !this.plan
			&& h("button", { type: "button", class: "pe-btn pe-btn-dark", onclick: () => { this.enterPlan(code); this.renderPanel(code); } }, "View 3D floor plan");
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
			h("div", { class: "pe-x-actions" }, layoutBtn, enquire, share),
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
