import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { PointerLockControls } from "three/examples/jsm/controls/PointerLockControls.js";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

/*
 * Reality Flow Unit Explorer -- Phase 0.
 *
 * Everything drawn here is procedurally generated, stylised geometry
 * (window-and-balcony towers, pitched-roof houses, flat subdivided land
 * plots, box-and-furniture room layouts) driven by real catalogue data
 * (status, price, area) fetched from the public API -- no external renders
 * or AI image tools, just more Three.js: bloom post-processing, emissive
 * "lit window" glow (deterministic per floor, independent of the status
 * tint), an IBL environment for reflections, procedural trees/skyline, and
 * a cinematic fly-in on load. There are no real architect models or floor
 * plans yet -- see docs/PHASE0_PLAN.md. Phase 3 replaces the geometry
 * wholesale; this file's job is to prove the interaction model (lighting,
 * click-to-inspect, walk mode, fallback) works.
 */

const root = document.getElementById("pe-explorer");
const slug = root.dataset.slug;
const canvas = document.getElementById("pe-explorer-canvas");
const fallbackCanvas = document.getElementById("pe-explorer-fallback");
const loadingEl = document.getElementById("pe-explorer-loading");
const unitPanel = document.getElementById("pe-explorer-unit-panel");
const unitBody = document.getElementById("pe-explorer-unit-body");
const breadcrumbEl = document.getElementById("pe-explorer-breadcrumb");

const STATUS_COLORS = {
	Available: 0x3ba55d,
	Held: 0xe6b422,
	Reserved: 0xe6b422,
	Booked: 0xd98a2e,
	"Agreement Signed": 0xb5401f,
	Registered: 0x9b2c2c,
	"Handed Over": 0x9b2c2c,
	Cancelled: 0xe6b422,
	Blocked: 0x4a4a4a,
};

//: Everything past Booked in the 4.1 pipeline reads as "no longer available"
//: on the masterplan/tower view -- the explorer doesn't need to distinguish
//: Agreement Signed from Registered from Handed Over at a glance.
const SOLD_LIKE_STATUSES = new Set(["Agreement Signed", "Registered", "Handed Over"]);

//: Project types rendered as standalone houses (box body + pitched roof) on
//: the masterplan, rather than flat subdivided land plots.
const HOUSE_LIKE_PROJECT_TYPES = new Set(["Housing", "Villa"]);

// Fixed, never status-driven -- these are structural/decorative tones so
// they never compete with the one color signal that matters (unit status).
const ROOF_COLOR = 0x6b4a3a;
const DOOR_COLOR = 0x2b1f17;
const WINDOW_COLOR = 0x9fd2ff;
const LAWN_COLOR = 0x2f3a28;
const BALCONY_COLOR = 0x3a3a3f;
const PARAPET_COLOR = 0x2d2d31;

// Keyed by unit count per floor -- the facade is drawn neutral (white +
// dark window squares) so the existing per-floor MeshStandardMaterial.color
// tint (the actual status signal) keeps working untouched: texture * color,
// same as any other textured material.
const facadeTextureCache = new Map();
function facadeTexture(unitCount) {
	if (facadeTextureCache.has(unitCount)) return facadeTextureCache.get(unitCount);

	const canvas = document.createElement("canvas");
	canvas.width = 128;
	canvas.height = 64;
	const ctx = canvas.getContext("2d");
	ctx.fillStyle = "#ffffff";
	ctx.fillRect(0, 0, canvas.width, canvas.height);

	const cols = Math.max(unitCount * 2, 4);
	const gap = canvas.width / cols;
	const winW = gap * 0.55;
	const winH = canvas.height * 0.42;
	ctx.fillStyle = "rgba(10, 14, 22, 0.62)";
	for (let i = 0; i < cols; i++) {
		ctx.fillRect(i * gap + gap * 0.22, canvas.height * 0.22, winW, winH);
	}

	const texture = new THREE.CanvasTexture(canvas);
	texture.colorSpace = THREE.SRGBColorSpace;
	facadeTextureCache.set(unitCount, texture);
	return texture;
}

// A tiny deterministic PRNG (not Math.random()) -- the same floor must look
// the same on every reload/poll, not re-roll its lit windows at random.
function seededRandom(seed) {
	let s = seed % 2147483647;
	if (s <= 0) s += 2147483646;
	return () => {
		s = (s * 16807) % 2147483647;
		return (s - 1) / 2147483646;
	};
}

function hashString(str) {
	let h = 0;
	for (let i = 0; i < str.length; i++) h = (h * 31 + str.charCodeAt(i)) | 0;
	return Math.abs(h) || 1;
}

// A second, independent texture on the same facade: mostly black, with a
// deterministic random subset of windows drawn as warm, bloom-friendly
// emissive squares. Applied as emissiveMap so it never interacts with the
// status color tint on the base map/color (see facadeTexture() above).
const emissiveTextureCache = new Map();
function litWindowsTexture(unitCount, seed) {
	const key = `${unitCount}:${seed}`;
	if (emissiveTextureCache.has(key)) return emissiveTextureCache.get(key);

	const canvas = document.createElement("canvas");
	canvas.width = 128;
	canvas.height = 64;
	const ctx = canvas.getContext("2d");
	ctx.fillStyle = "#000000";
	ctx.fillRect(0, 0, canvas.width, canvas.height);

	const cols = Math.max(unitCount * 2, 4);
	const gap = canvas.width / cols;
	const winW = gap * 0.55;
	const winH = canvas.height * 0.42;
	const rand = seededRandom(seed);
	for (let i = 0; i < cols; i++) {
		if (rand() < 0.6) {
			ctx.fillStyle = "rgba(255, 196, 120, 0.95)";
			ctx.fillRect(i * gap + gap * 0.22, canvas.height * 0.22, winW, winH);
		}
	}

	const texture = new THREE.CanvasTexture(canvas);
	texture.colorSpace = THREE.SRGBColorSpace;
	emissiveTextureCache.set(key, texture);
	return texture;
}

// A flat silhouette, not real geometry -- drawn once and placed far behind
// the scene as a backdrop plane, the same "bake it into a canvas" approach
// as the facade/window textures above.
function skylineTexture() {
	const canvas = document.createElement("canvas");
	canvas.width = 1024;
	canvas.height = 256;
	const ctx = canvas.getContext("2d");
	const rand = seededRandom(42);
	let x = 0;
	while (x < canvas.width) {
		const w = 24 + rand() * 50;
		const h = 60 + rand() * 170;
		ctx.fillStyle = "rgba(18, 15, 22, 0.8)";
		ctx.fillRect(x, canvas.height - h, w, h);
		ctx.fillStyle = "rgba(255, 200, 140, 0.55)";
		for (let i = 0; i < Math.floor(h / 20); i++) {
			if (rand() < 0.4) ctx.fillRect(x + w * 0.35, canvas.height - h + i * 18 + 6, 3, 5);
		}
		x += w + 6;
	}
	const texture = new THREE.CanvasTexture(canvas);
	texture.colorSpace = THREE.SRGBColorSpace;
	return texture;
}

function makeTree(scale) {
	const group = new THREE.Group();
	const trunk = new THREE.Mesh(
		new THREE.CylinderGeometry(0.12 * scale, 0.16 * scale, 1.4 * scale, 6),
		new THREE.MeshStandardMaterial({ color: 0x4a3626, roughness: 0.9 })
	);
	trunk.position.y = 0.7 * scale;
	trunk.castShadow = true;
	group.add(trunk);

	const canopy = new THREE.Mesh(
		new THREE.SphereGeometry(0.9 * scale, 7, 6),
		new THREE.MeshStandardMaterial({ color: 0x25381f, roughness: 0.85 })
	);
	canopy.position.y = 1.7 * scale;
	canopy.scale.y = 1.15;
	canopy.castShadow = true;
	group.add(canopy);

	return group;
}

const LIGHTING_PRESETS = {
	day: { sky: 0x9fd2ff, ambient: 0xffffff, ambientIntensity: 0.9, sun: 0xffffff, sunIntensity: 1.1, fog: 0x9fd2ff },
	dusk: { sky: 0xd9793f, ambient: 0xffad6b, ambientIntensity: 0.6, sun: 0xffb37a, sunIntensity: 0.85, fog: 0x6b3d3a },
	night: { sky: 0x05060f, ambient: 0x3a4a6b, ambientIntensity: 0.35, sun: 0x8fa8ff, sunIntensity: 0.35, fog: 0x05060f },
};

// Phase 9b: the lighting control used to be 3 discrete preset buttons; now a
// single continuous slider (0=day, 50=dusk, 100=night), interpolating
// linearly between whichever two named presets straddle it so the sky/fog/
// sun still land on the same hand-tuned colors at the slider's midpoints.
function lerp(a, b, t) {
	return a + (b - a) * t;
}

function lerpColorHex(a, b, t) {
	return new THREE.Color(a).lerp(new THREE.Color(b), t).getHex();
}

function presetAtT(t) {
	const [p0, p1, localT] =
		t <= 0.5
			? [LIGHTING_PRESETS.day, LIGHTING_PRESETS.dusk, t / 0.5]
			: [LIGHTING_PRESETS.dusk, LIGHTING_PRESETS.night, (t - 0.5) / 0.5];
	return {
		sky: lerpColorHex(p0.sky, p1.sky, localT),
		ambient: lerpColorHex(p0.ambient, p1.ambient, localT),
		ambientIntensity: lerp(p0.ambientIntensity, p1.ambientIntensity, localT),
		sun: lerpColorHex(p0.sun, p1.sun, localT),
		sunIntensity: lerp(p0.sunIntensity, p1.sunIntensity, localT),
		fog: lerpColorHex(p0.fog, p1.fog, localT),
	};
}

const prefersReducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;

function hasWebGL() {
	try {
		const c = document.createElement("canvas");
		return !!(window.WebGLRenderingContext && (c.getContext("webgl") || c.getContext("experimental-webgl")));
	} catch {
		return false;
	}
}

async function fetchJSON(method, params) {
	const qs = new URLSearchParams(params).toString();
	const res = await fetch(`/api/method/${method}?${qs}`, { headers: { Accept: "application/json" } });
	if (!res.ok) throw new Error(`${method} failed: ${res.status}`);
	const body = await res.json();
	return body.message;
}

function statusColor(statuses) {
	if (statuses.every((s) => s === "Available")) return STATUS_COLORS.Available;
	if (statuses.every((s) => SOLD_LIKE_STATUSES.has(s) || s === "Blocked")) return STATUS_COLORS.Registered;
	return STATUS_COLORS.Booked;
}

class Explorer {
	constructor(data, version) {
		this.data = data;
		this.version = version;
		this.breadcrumb = [data.project.project_name];
		this.walkMode = false;
		this.floorGroups = [];
		this.plotMeshes = [];
		this.openUnitCode = null;
		this.openContractName = null;

		this.scene = new THREE.Scene();
		this.camera = new THREE.PerspectiveCamera(55, window.innerWidth / window.innerHeight, 0.1, 2000);
		this.camera.position.set(40, 40, 60);

		this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
		this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
		this.renderer.setSize(window.innerWidth, window.innerHeight);
		this.renderer.shadowMap.enabled = true;
		this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
		this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
		this.renderer.toneMappingExposure = 1.05;
		this.renderer.outputColorSpace = THREE.SRGBColorSpace;

		// A generic indoor-ish IBL environment (not a real place, just a
		// Three.js reference scene baked to a cubemap) so glass/metal/water
		// materials get believable reflections without loading an HDR asset.
		const pmrem = new THREE.PMREMGenerator(this.renderer);
		this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
		pmrem.dispose();

		this.composer = new EffectComposer(this.renderer);
		this.composer.addPass(new RenderPass(this.scene, this.camera));
		// A high threshold so only genuinely emissive pixels (lit windows)
		// bloom -- the sky/fog/sun are bright too, but flat (non-emissive)
		// color, so they stay under it and don't wash the whole frame out.
		this.bloomPass = new UnrealBloomPass(new THREE.Vector2(window.innerWidth, window.innerHeight), 0.45, 0.4, 0.92);
		this.composer.addPass(this.bloomPass);
		this.composer.addPass(new OutputPass());

		this.orbit = new OrbitControls(this.camera, this.renderer.domElement);
		this.orbit.target.set(0, 5, 0);
		this.orbit.enableDamping = true;

		this.pointerLock = new PointerLockControls(this.camera, this.renderer.domElement);
		this.keys = {};
		window.addEventListener("keydown", (e) => (this.keys[e.code] = true));
		window.addEventListener("keyup", (e) => (this.keys[e.code] = false));

		this.ambient = new THREE.AmbientLight(0xffffff, 1);
		this.sun = new THREE.DirectionalLight(0xffffff, 1);
		this.sun.position.set(60, 100, 40);
		this.sun.castShadow = true;
		this.sun.shadow.mapSize.set(2048, 2048);
		this.sun.shadow.bias = -0.0005;
		// A fixed frustum tied to the ground plane's half-size, not fitted to
		// the built scene -- the masterplan spreads towers and plots far
		// apart, so fitting tightly to both would blow the frustum out anyway.
		this.sun.shadow.camera.left = -200;
		this.sun.shadow.camera.right = 200;
		this.sun.shadow.camera.top = 200;
		this.sun.shadow.camera.bottom = -200;
		this.sun.shadow.camera.near = 10;
		this.sun.shadow.camera.far = 400;
		this.sun.shadow.camera.updateProjectionMatrix();
		this.scene.add(this.ambient, this.sun, this.sun.target);

		this.ground = new THREE.Mesh(
			new THREE.PlaneGeometry(400, 400),
			new THREE.MeshStandardMaterial({ color: 0x1c1c22 })
		);
		this.ground.rotation.x = -Math.PI / 2;
		this.ground.receiveShadow = true;
		this.scene.add(this.ground);

		this.raycaster = new THREE.Raycaster();
		this.pointer = new THREE.Vector2();
		this.renderer.domElement.addEventListener("click", (e) => this.onClick(e));

		this.setLighting(0.5);
		this.buildTowers();
		this.buildPlots();
		this.buildSkyline();
		this.buildLandscaping();
		this.buildPicker();
		// The camera used to sit at a fixed (40, 40, 60) regardless of the
		// project's actual scale -- fine for a 3-4 floor test building, but a
		// real 15-floor tower dwarfed it, so the initial view was just a
		// close-up of one facade. Frame whatever got built instead.
		this.frameScene();

		window.addEventListener("resize", () => this.onResize());
		document
			.getElementById("pe-explorer-time-slider")
			.addEventListener("input", (e) => this.setLighting(Number(e.target.value) / 100));
		document.getElementById("pe-explorer-walk").addEventListener("click", () => this.toggleWalk());
		document.getElementById("pe-explorer-unit-close").addEventListener("click", () => this.hideUnitPanel());

		const floorplanBtn = document.getElementById("pe-explorer-floorplan-btn");
		if (this.data.sample_floor_plan) {
			floorplanBtn.hidden = false;
			floorplanBtn.addEventListener("click", () => this.showFloorPlan());
		}
		document
			.getElementById("pe-explorer-floorplan-close")
			.addEventListener("click", () => (document.getElementById("pe-explorer-floorplan-panel").hidden = true));

		this.autoTourEnabled = !prefersReducedMotion;
		this.clock = new THREE.Clock();
		this.animate();

		// Anonymous visitors only ever poll for changes (no realtime push to a
		// guest) -- staff get frappe.publish_realtime directly instead, but
		// there's no signed-in staff screen for this explorer yet to listen
		// for it. See docs/PHASE1_PLAN.md.
		this.pollTimer = setInterval(() => this.pollForUpdates(), 4000);
	}

	async pollForUpdates() {
		try {
			const latestVersion = await fetchJSON("prime_estate.services.explorer.get_version", { slug });
			if (latestVersion === this.version) return;
			this.version = latestVersion;
			const data = await fetchJSON("prime_estate.services.explorer.get_explorer_data", { slug });
			this.applyLiveUpdate(data);
		} catch (err) {
			// A missed poll isn't fatal -- the next one 4s later will catch up.
			console.error(err);
		}
	}

	applyLiveUpdate(data) {
		this.data = data;

		data.towers.forEach((tower) => {
			tower.floors.forEach((floor) => {
				const mesh = this.floorGroups.find(
					(m) => m.userData.building_label === tower.building_label && m.userData.floor_no === floor.floor_no
				);
				if (!mesh) return;
				mesh.userData.units = floor.units;
				mesh.material.color.set(statusColor(floor.units.map((u) => u.status)));
			});
		});

		(data.masterplan.plots || []).forEach((plot) => {
			const mesh = this.plotMeshes.find((m) => m.userData.unit.unit_code === plot.unit_code);
			if (!mesh) return;
			mesh.userData.unit = plot;
			const color = STATUS_COLORS[plot.status] || 0x888888;
			(mesh.userData.statusMaterials || []).forEach((mat) => mat.color.set(color));
		});

		if (this.openUnitCode) {
			const openContractName = this.openContractName;
			Promise.all([
				fetchJSON("prime_estate.services.explorer.get_unit", { unit_code: this.openUnitCode }),
				openContractName
					? fetchJSON("prime_estate.services.unit_qr.get_contract_status", { contract: openContractName }).catch(
							() => null
						)
					: Promise.resolve(null),
			])
				.then(([u, contract]) => this.showUnit(u, contract))
				.catch(() => {});
		}
	}

	setLighting(t) {
		const preset = presetAtT(Math.max(0, Math.min(1, t)));
		this.scene.background = new THREE.Color(preset.sky);
		this.scene.fog = new THREE.Fog(preset.fog, 80, 420);
		this.ambient.color.set(preset.ambient);
		this.ambient.intensity = preset.ambientIntensity;
		this.sun.color.set(preset.sun);
		this.sun.intensity = preset.sunIntensity;
	}

	frameScene() {
		// expandByObject() reads each mesh's matrixWorld, which is only
		// propagated from .position on a render tick -- none has happened
		// yet this early in the constructor, so force it or every mesh
		// still reads as sitting at the origin.
		this.scene.updateMatrixWorld(true);

		const box = new THREE.Box3();
		[...this.floorGroups, ...this.plotMeshes].forEach((mesh) => box.expandByObject(mesh));
		if (box.isEmpty()) return;

		const size = box.getSize(new THREE.Vector3());
		const center = box.getCenter(new THREE.Vector3());
		const maxDim = Math.max(size.x, size.y, size.z);
		const distance = (maxDim / (2 * Math.tan((this.camera.fov * Math.PI) / 360))) * 1.4;
		const heroPosition = new THREE.Vector3(
			center.x + distance * 0.6,
			center.y + distance * 0.5,
			center.z + distance * 0.8
		);

		if (prefersReducedMotion) {
			this.camera.position.copy(heroPosition);
		} else {
			// A wide, high establishing shot that eases into the hero framing
			// over a couple of seconds -- see the intro branch in animate().
			this.camera.position.set(
				center.x + distance * 1.8,
				center.y + distance * 1.7,
				center.z + distance * 2.3
			);
			this.introFrom = this.camera.position.clone();
			this.introTo = heroPosition;
			this.introElapsed = 0;
			this.introDuration = 2.4;
		}
		this.orbit.target.copy(center);
		this.orbit.update();

		// The auto-tour orbit (see animate()) used to fly a fixed radius-70
		// circle around (0, 8, 0) -- fine for the small building this was
		// prototyped against, but it fought this framing on any real-scale
		// project by recentering the camera on a point/radius with no
		// relation to what actually got built. Keep the fitted values so the
		// tour orbits the scene that is actually on screen.
		this.autoTourCenter = center;
		this.autoTourRadius = distance;
	}

	buildTowers() {
		const FLOOR_HEIGHT = 3.2;
		const UNIT_SIZE = 4;
		const TOWER_GAP = 22;
		this.data.towers.forEach((tower, towerIndex) => {
			const towerX = towerIndex * TOWER_GAP - ((this.data.towers.length - 1) * TOWER_GAP) / 2;
			const group = new THREE.Group();
			group.userData = { kind: "tower", building_label: tower.building_label };
			const floorCount = tower.floors.length;

			tower.floors.forEach((floor, floorIndex) => {
				const unitCount = Math.max(floor.units.length, 1);
				const width = unitCount * UNIT_SIZE;
				const depth = UNIT_SIZE * 1.4;
				const color = statusColor(floor.units.map((u) => u.status));
				const floorMesh = new THREE.Mesh(
					new THREE.BoxGeometry(width, FLOOR_HEIGHT * 0.92, depth),
					new THREE.MeshStandardMaterial({
						map: facadeTexture(unitCount),
						color,
						metalness: 0.15,
						roughness: 0.6,
						emissive: 0xffc478,
						emissiveMap: litWindowsTexture(unitCount, hashString(`${tower.building_label}-${floor.floor_no}`)),
						emissiveIntensity: 1.6,
					})
				);
				floorMesh.position.set(towerX, floor.floor_no * FLOOR_HEIGHT + FLOOR_HEIGHT / 2, 0);
				floorMesh.castShadow = true;
				floorMesh.receiveShadow = true;
				floorMesh.userData = {
					kind: "floor",
					building_label: tower.building_label,
					floor_no: floor.floor_no,
					units: floor.units,
					baseY: floorMesh.position.y,
				};

				// A thin cantilevered ledge at the front of each floor reads as
				// a balcony line. Fixed tone -- see HOUSE_LIKE_PROJECT_TYPES
				// comment above on why decoration never carries status color.
				const balcony = new THREE.Mesh(
					new THREE.BoxGeometry(width * 0.98, FLOOR_HEIGHT * 0.06, depth + 0.6),
					new THREE.MeshStandardMaterial({ color: BALCONY_COLOR, metalness: 0.3, roughness: 0.5 })
				);
				balcony.position.set(0, -FLOOR_HEIGHT * 0.42, 0.3);
				balcony.castShadow = true;
				floorMesh.add(balcony);

				if (floorIndex === floorCount - 1) {
					// Parapet cap on the roof floor so the tower doesn't just
					// stop dead at the last storey.
					const parapet = new THREE.Mesh(
						new THREE.BoxGeometry(width * 1.02, FLOOR_HEIGHT * 0.18, depth * 1.02),
						new THREE.MeshStandardMaterial({ color: PARAPET_COLOR, roughness: 0.8 })
					);
					parapet.position.y = FLOOR_HEIGHT * 0.55;
					parapet.castShadow = true;
					floorMesh.add(parapet);
				}

				group.add(floorMesh);
				this.floorGroups.push(floorMesh);
			});

			this.scene.add(group);
		});
	}

	buildPlots() {
		const plots = this.data.masterplan.plots || [];
		const isHouseLike = HOUSE_LIKE_PROJECT_TYPES.has(this.data.project.project_type);
		const cols = Math.ceil(Math.sqrt(plots.length || 1));
		const size = 10;

		plots.forEach((plot, i) => {
			const col = i % cols;
			const row = Math.floor(i / cols);
			const color = STATUS_COLORS[plot.status] || 0x888888;
			const mesh = isHouseLike ? this.buildHouse(color, size) : this.buildLandPlot(color, size);
			mesh.position.set((col - cols / 2) * size + 120, 0, row * size);
			mesh.userData.kind = "plot";
			mesh.userData.unit = plot;
			this.scene.add(mesh);
			this.plotMeshes.push(mesh);
		});
	}

	buildHouse(statusColorHex, size) {
		const bodyWidth = size * 0.62;
		const bodyDepth = size * 0.5;
		const bodyHeight = 2.6;
		const group = new THREE.Group();

		const pad = new THREE.Mesh(
			new THREE.BoxGeometry(size * 0.92, 0.3, size * 0.92),
			new THREE.MeshStandardMaterial({ color: LAWN_COLOR, roughness: 0.95 })
		);
		pad.position.y = 0.15;
		pad.receiveShadow = true;
		group.add(pad);

		const bodyY = 0.3 + bodyHeight / 2;
		const body = new THREE.Mesh(
			new THREE.BoxGeometry(bodyWidth, bodyHeight, bodyDepth),
			new THREE.MeshStandardMaterial({ color: statusColorHex, roughness: 0.75 })
		);
		body.position.y = bodyY;
		body.castShadow = true;
		body.receiveShadow = true;
		group.add(body);

		// A 4-sided cone is a square pyramid -- rotate 45deg so its edges
		// land on the body box's edges instead of on its corners.
		const roofHeight = bodyHeight * 0.55;
		const roof = new THREE.Mesh(
			new THREE.ConeGeometry(Math.max(bodyWidth, bodyDepth) * 0.78, roofHeight, 4),
			new THREE.MeshStandardMaterial({ color: ROOF_COLOR, roughness: 0.85 })
		);
		roof.rotation.y = Math.PI / 4;
		roof.position.y = bodyY + bodyHeight / 2 + roofHeight / 2;
		roof.castShadow = true;
		group.add(roof);

		const door = new THREE.Mesh(
			new THREE.PlaneGeometry(bodyWidth * 0.18, bodyHeight * 0.55),
			new THREE.MeshStandardMaterial({ color: DOOR_COLOR, roughness: 0.6 })
		);
		door.position.set(0, bodyY - bodyHeight * 0.18, bodyDepth / 2 + 0.01);
		group.add(door);

		[-1, 1].forEach((side) => {
			const windowMesh = new THREE.Mesh(
				new THREE.PlaneGeometry(bodyWidth * 0.16, bodyHeight * 0.26),
				new THREE.MeshStandardMaterial({ color: WINDOW_COLOR, roughness: 0.4, metalness: 0.2 })
			);
			windowMesh.position.set(side * bodyWidth * 0.3, bodyY + bodyHeight * 0.1, bodyDepth / 2 + 0.01);
			group.add(windowMesh);
		});

		group.userData = { statusMaterials: [body.material] };
		return group;
	}

	buildLandPlot(statusColorHex, size) {
		const group = new THREE.Group();

		const pad = new THREE.Mesh(
			new THREE.BoxGeometry(size * 0.9, 0.3, size * 0.9),
			new THREE.MeshStandardMaterial({ color: LAWN_COLOR, roughness: 0.95 })
		);
		pad.position.y = 0.15;
		pad.receiveShadow = true;
		group.add(pad);

		// A plain colored slab reads as "the whole plot is this color", which
		// is odd for bare land -- a boundary outline + a status flag (like a
		// surveyor's marker) keeps the ground looking like ground.
		const outline = new THREE.LineSegments(
			new THREE.EdgesGeometry(new THREE.BoxGeometry(size * 0.92, 0.32, size * 0.92)),
			new THREE.LineBasicMaterial({ color: statusColorHex })
		);
		outline.position.y = 0.16;
		group.add(outline);

		const pole = new THREE.Mesh(
			new THREE.CylinderGeometry(0.05, 0.05, 2.2, 6),
			new THREE.MeshStandardMaterial({ color: 0x3a3a3f })
		);
		pole.position.set(size * 0.32, 1.25, size * 0.32);
		pole.castShadow = true;
		group.add(pole);

		const flag = new THREE.Mesh(
			new THREE.PlaneGeometry(0.9, 0.55),
			new THREE.MeshStandardMaterial({ color: statusColorHex, side: THREE.DoubleSide })
		);
		flag.position.set(size * 0.32 + 0.46, 2.1, size * 0.32);
		group.add(flag);

		group.userData = { statusMaterials: [outline.material, flag.material] };
		return group;
	}

	// Phase 9b: a floor/unit picker in the topbar -- previously the only way
	// to reach a floor or plot was to find it by eye and click it in the 3D
	// view, which doesn't scale to a real 15-floor tower or a 200-plot land
	// subdivision, and is awkward on a touch screen besides.
	buildPicker() {
		const picker = document.getElementById("pe-explorer-picker");

		this.data.towers.forEach((tower) => {
			tower.floors.forEach((floor) => {
				const opt = document.createElement("option");
				opt.value = `floor:${tower.building_label}:${floor.floor_no}`;
				const unitWord = floor.units.length === 1 ? "unit" : "units";
				opt.textContent = `${tower.building_label} · Floor ${floor.floor_no} (${floor.units.length} ${unitWord})`;
				picker.appendChild(opt);
			});
		});

		(this.data.masterplan.plots || []).forEach((plot) => {
			const opt = document.createElement("option");
			opt.value = `unit:${plot.unit_code}`;
			opt.textContent = `${plot.unit_code} · ${plot.status}`;
			picker.appendChild(opt);
		});

		if (picker.options.length <= 1) {
			picker.hidden = true;
			return;
		}

		picker.addEventListener("change", () => {
			const [kind, a, b] = picker.value.split(":");
			if (kind === "floor") {
				const mesh = this.floorGroups.find(
					(m) => m.userData.building_label === a && m.userData.floor_no === Number(b)
				);
				if (mesh) this.explodeFloor(mesh);
			} else if (kind === "unit") {
				fetchJSON("prime_estate.services.explorer.get_unit", { unit_code: a }).then((u) => this.showUnit(u));
			}
			picker.value = "";
		});
	}

	buildSkyline() {
		const skyline = new THREE.Mesh(
			new THREE.PlaneGeometry(900, 220),
			new THREE.MeshBasicMaterial({ map: skylineTexture(), transparent: true, depthWrite: false })
		);
		skyline.position.set(0, 100, -260);
		this.scene.add(skyline);
	}

	buildLandscaping() {
		// Only the tower masterplan gets the hero pool + tree ring -- a bare
		// land subdivision or a street of houses doesn't read as "landscaped"
		// the same way, and scattering trees across 200 plots would just be
		// noise, not atmosphere.
		if (!this.floorGroups.length) return;

		const box = new THREE.Box3();
		this.floorGroups.forEach((m) => box.expandByObject(m));
		const size = box.getSize(new THREE.Vector3());
		const center = box.getCenter(new THREE.Vector3());
		const spread = Math.max(size.x, size.z) * 0.9;

		const rand = seededRandom(7);
		for (let i = 0; i < 24; i++) {
			const tree = makeTree(0.8 + rand() * 0.6);
			const angle = rand() * Math.PI * 2;
			const radius = spread * 0.55 + rand() * spread * 0.35;
			tree.position.set(center.x + Math.cos(angle) * radius, 0, center.z + Math.sin(angle) * radius);
			this.scene.add(tree);
		}

		// A low-roughness slab reflects the IBL environment (and, with
		// bloom, the towers' own lit windows) enough to read as a pool
		// without the cost of a true planar reflection render pass.
		const pool = new THREE.Mesh(
			new THREE.PlaneGeometry(size.x * 0.9, 10),
			new THREE.MeshStandardMaterial({ color: 0x0c3a46, roughness: 0.08, metalness: 0.35 })
		);
		pool.rotation.x = -Math.PI / 2;
		pool.position.set(center.x, 0.05, center.z + size.z / 2 + 8);
		pool.receiveShadow = true;
		this.scene.add(pool);
	}

	onClick(event) {
		const rect = this.renderer.domElement.getBoundingClientRect();
		this.pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
		this.pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
		this.raycaster.setFromCamera(this.pointer, this.camera);
		// Recursive: houses/land plots are now Groups of several child meshes
		// (body, roof, door, flag...), so a hit can land on a child that
		// carries no userData of its own -- walk up to the ancestor that does.
		const hits = this.raycaster.intersectObjects([...this.floorGroups, ...this.plotMeshes], true);
		if (!hits.length) return;
		let obj = hits[0].object;
		while (obj && !obj.userData.kind) obj = obj.parent;
		if (!obj) return;

		if (obj.userData.kind === "plot") {
			this.showUnit(obj.userData.unit);
		} else if (obj.userData.kind === "floor") {
			this.explodeFloor(obj);
		}
	}

	explodeFloor(floorMesh) {
		const { units, floor_no, building_label, baseY } = floorMesh.userData;
		const exploded = floorMesh.userData.exploded;
		floorMesh.position.y = exploded ? baseY : baseY + 6;
		floorMesh.userData.exploded = !exploded;
		this.breadcrumb = [this.data.project.project_name, building_label, `Floor ${floor_no}`];
		this.renderBreadcrumb();

		if (units.length === 1) {
			this.showUnit(units[0]);
		} else if (units.length) {
			// Multiple units on this floor: show a quick picker in the panel.
			unitPanel.hidden = false;
			unitBody.innerHTML =
				`<h3>${building_label} &middot; Floor ${floor_no}</h3>` +
				units
					.map(
						(u) =>
							`<div class="row"><a href="#" data-unit="${u.unit_code}" style="color:#e4c773;">${u.unit_code}</a><span>${u.status}</span></div>`
					)
					.join("");
			unitBody.querySelectorAll("[data-unit]").forEach((a) =>
				a.addEventListener("click", (e) => {
					e.preventDefault();
					fetchJSON("prime_estate.services.explorer.get_unit", { unit_code: a.dataset.unit }).then((u) =>
						this.showUnit(u)
					);
				})
			);
		}
	}

	showUnit(unit, contractStatus) {
		this.openUnitCode = unit.unit_code;
		// Only ever set from a Phase 6d QR code's own `?contract=` param (read once
		// in main(), then re-fetched alongside every live-refresh in
		// applyLiveUpdate()) -- a plain plot/floor click always calls this with one
		// argument, which clears any previously-open contract rather than leaving a
		// stale one attached to a different unit.
		this.openContractName = contractStatus === undefined ? null : contractStatus ? contractStatus.contract : null;
		unitPanel.hidden = false;
		const price = unit.list_price ? `LKR ${Number(unit.list_price).toLocaleString()}` : "Price on request";
		const money = (n) => `LKR ${Number(n).toLocaleString()}`;
		unitBody.innerHTML = `
			<h3>${unit.unit_code}</h3>
			<span class="status-pill" style="background:#${(STATUS_COLORS[unit.status] || 0x888888).toString(16)};color:#0b0b0c;">${unit.status}</span>
			<div class="row"><span>Price</span><span>${price}</span></div>
			${unit.area_carpet ? `<div class="row"><span>Carpet Area</span><span>${unit.area_carpet} sq ft</span></div>` : ""}
			${unit.plot_extent_perches ? `<div class="row"><span>Plot Extent</span><span>${unit.plot_extent_perches} perches</span></div>` : ""}
			${unit.facing ? `<div class="row"><span>Facing</span><span>${unit.facing}</span></div>` : ""}
			${unit.view_tags ? `<div class="row"><span>View</span><span>${unit.view_tags}</span></div>` : ""}
			${unit.floor_no !== null && unit.floor_no !== undefined ? `<div class="row"><span>Floor</span><span>${unit.floor_no}</span></div>` : ""}
			${unit.sun_exposure ? `<div class="row" title="${unit.sun_exposure.disclaimer}"><span>Sun Exposure</span><span>${unit.sun_exposure.seasons.equinox.exposure}</span></div>` : ""}
			${
				contractStatus
					? `
			<h4>Your Contract</h4>
			<div class="row"><span>Agreed Price</span><span>${money(contractStatus.agreed_price)}</span></div>
			<div class="row"><span>Paid to Date</span><span>${money(contractStatus.paid_to_date)}</span></div>
			<div class="row"><span>Next Due</span><span>${
				contractStatus.next_due_date ? `${contractStatus.next_due_date} &middot; ${money(contractStatus.next_due_amount)}` : "Fully paid"
			}</span></div>
			`
					: `
			<h4>Interested in this unit?</h4>
			<form id="pe-explorer-enquiry-form" class="pe-explorer-enquiry-form">
				<input type="text" name="prospect_name" placeholder="Your name" required maxlength="140">
				<input type="tel" name="phone" placeholder="Phone number" required maxlength="40">
				<button type="submit">Enquire / Book a Viewing</button>
				<p class="pe-explorer-form-status" role="status" aria-live="polite"></p>
			</form>
			`
			}
		`;

		// Only ever shown for a unit with no contract of the viewer's own already
		// open above (see the ternary just above) -- wires to the same guest-safe
		// endpoint Phase 9a's public enquiry form posts to.
		const form = document.getElementById("pe-explorer-enquiry-form");
		if (form) this.wireEnquiryForm(form, unit.unit_code);
	}

	wireEnquiryForm(form, unitCode) {
		const statusEl = form.querySelector(".pe-explorer-form-status");
		const submitBtn = form.querySelector("button[type=submit]");
		form.addEventListener("submit", (event) => {
			event.preventDefault();
			const data = new FormData(form);
			submitBtn.disabled = true;
			statusEl.textContent = "";
			statusEl.classList.remove("ok", "error");

			const headers = { "Content-Type": "application/json", Accept: "application/json" };
			if (window.frappe?.csrf_token) headers["X-Frappe-CSRF-Token"] = window.frappe.csrf_token;

			fetch("/api/method/prime_estate.services.leads.submit_enquiry", {
				method: "POST",
				headers,
				body: JSON.stringify({
					project: slug,
					unit_code: unitCode,
					prospect_name: data.get("prospect_name"),
					phone: data.get("phone"),
				}),
			})
				.then((res) => res.json().then((body) => ({ ok: res.ok, body })))
				.then(({ ok, body }) => {
					submitBtn.disabled = false;
					if (!ok) {
						let message = "Something went wrong. Please try again.";
						try {
							message = JSON.parse(JSON.parse(body._server_messages)[0]).message || message;
						} catch {
							/* fall back to the generic message above */
						}
						statusEl.classList.add("error");
						statusEl.textContent = message;
						return;
					}
					form.reset();
					statusEl.classList.add("ok");
					statusEl.textContent = "Thanks -- our sales team will call you soon.";
				})
				.catch(() => {
					submitBtn.disabled = false;
					statusEl.classList.add("error");
					statusEl.textContent = "Something went wrong. Please check your connection and try again.";
				});
		});
	}

	hideUnitPanel() {
		this.openUnitCode = null;
		this.openContractName = null;
		unitPanel.hidden = true;
	}

	// Phase 9b: a minimal top-down render of get_explorer_data()'s own
	// sample_floor_plan -- computed server-side since Phase 0 (services/
	// floorplan.py) but never actually drawn anywhere until now. Deliberately
	// plain (rectangles + room labels, no doors/furniture): it's a
	// procedurally generated placeholder layout, not a real architect plan
	// (see floorplan.py's own docstring and the disclaimer this renders),
	// and dressing it up further would overstate what it is.
	showFloorPlan() {
		const plan = this.data.sample_floor_plan;
		if (!plan) return;
		const scale = 40;
		const pad = 20;
		const svgWidth = plan.total_width_m * scale + pad * 2;
		const svgHeight = plan.total_depth_m * scale + pad * 2;
		const rooms = plan.rooms
			.map(
				(r) => `
				<rect x="${r.x * scale + pad}" y="${r.y * scale + pad}" width="${r.w * scale}" height="${r.h * scale}"
					fill="rgba(201, 163, 75, 0.12)" stroke="#c9a34b" stroke-width="1.5"></rect>
				<text x="${(r.x + r.w / 2) * scale + pad}" y="${(r.y + r.h / 2) * scale + pad}"
					text-anchor="middle" dominant-baseline="middle" fill="#e4c773" font-size="12">${r.room_type}</text>`
			)
			.join("");

		document.getElementById("pe-explorer-floorplan-body").innerHTML = `
			<h3>Sample Floor Plan</h3>
			<svg viewBox="0 0 ${svgWidth} ${svgHeight}" role="img" aria-label="Sample floor plan layout">${rooms}</svg>
			<p class="pe-explorer-floorplan-meta">${plan.total_area_sqft} sq ft total</p>
			<p class="pe-explorer-floorplan-disclaimer">${plan.disclaimer}</p>
		`;
		document.getElementById("pe-explorer-floorplan-panel").hidden = false;
	}

	renderBreadcrumb() {
		breadcrumbEl.innerHTML = this.breadcrumb
			.filter(Boolean)
			.map((b, i) => `<span data-i="${i}">${b}</span>`)
			.join(" / ");
		// Previously styled as clickable (underline + pointer cursor) with no
		// handler actually attached -- only the root crumb (the project name)
		// has anywhere meaningful to go back to, so that's the one wired up.
		breadcrumbEl.querySelector('[data-i="0"]')?.addEventListener("click", () => this.resetView());
	}

	resetView() {
		this.floorGroups.forEach((mesh) => {
			if (mesh.userData.exploded) {
				mesh.position.y = mesh.userData.baseY;
				mesh.userData.exploded = false;
			}
		});
		this.breadcrumb = [this.data.project.project_name];
		this.renderBreadcrumb();
		this.hideUnitPanel();
	}

	toggleWalk() {
		this.walkMode = !this.walkMode;
		const btn = document.getElementById("pe-explorer-walk");
		btn.classList.toggle("active", this.walkMode);
		btn.textContent = this.walkMode ? "Exit walk mode" : "Walk mode";
		if (this.walkMode) {
			this.orbit.enabled = false;
			this.camera.position.set(0, 1.7, 30);
			this.pointerLock.lock();
		} else {
			this.pointerLock.unlock();
			this.orbit.enabled = true;
		}
	}

	updateWalk(delta) {
		if (!this.walkMode) return;
		const speed = 14 * delta;
		const forward = new THREE.Vector3();
		this.camera.getWorldDirection(forward);
		forward.y = 0;
		forward.normalize();
		const right = new THREE.Vector3().crossVectors(forward, this.camera.up);

		if (this.keys["KeyW"] || this.keys["ArrowUp"]) this.camera.position.addScaledVector(forward, speed);
		if (this.keys["KeyS"] || this.keys["ArrowDown"]) this.camera.position.addScaledVector(forward, -speed);
		if (this.keys["KeyA"] || this.keys["ArrowLeft"]) this.camera.position.addScaledVector(right, -speed);
		if (this.keys["KeyD"] || this.keys["ArrowRight"]) this.camera.position.addScaledVector(right, speed);

		// Simple arena clamp -- this is not wall collision; the real
		// floorplan_engine (Phase 3) is what adds that.
		this.camera.position.x = Math.max(-150, Math.min(150, this.camera.position.x));
		this.camera.position.z = Math.max(-150, Math.min(150, this.camera.position.z));
		this.camera.position.y = 1.7;
	}

	onResize() {
		this.camera.aspect = window.innerWidth / window.innerHeight;
		this.camera.updateProjectionMatrix();
		this.renderer.setSize(window.innerWidth, window.innerHeight);
		this.composer.setSize(window.innerWidth, window.innerHeight);
	}

	animate() {
		requestAnimationFrame(() => this.animate());
		const delta = this.clock.getDelta();
		if (this.introTo && this.introElapsed < this.introDuration) {
			this.introElapsed += delta;
			const t = Math.min(this.introElapsed / this.introDuration, 1);
			const eased = 1 - (1 - t) ** 3;
			this.camera.position.lerpVectors(this.introFrom, this.introTo, eased);
			this.camera.lookAt(this.autoTourCenter || new THREE.Vector3(0, 8, 0));
			this.orbit.update();
		} else if (this.walkMode) {
			this.updateWalk(delta);
		} else {
			this.orbit.update();
			if (this.autoTourEnabled) {
				const t = this.clock.elapsedTime * 0.03;
				const center = this.autoTourCenter || new THREE.Vector3(0, 8, 0);
				const radius = this.autoTourRadius || 70;
				this.camera.position.x = center.x + Math.sin(t) * radius;
				this.camera.position.z = center.z + Math.cos(t) * radius;
				this.camera.position.y = center.y + radius * 0.3;
				this.camera.lookAt(center);
			}
		}
		this.composer.render();
	}
}

function renderFallback(data) {
	canvas.style.display = "none";
	fallbackCanvas.style.display = "block";
	const ctx = fallbackCanvas.getContext("2d");
	fallbackCanvas.width = window.innerWidth;
	fallbackCanvas.height = window.innerHeight;
	ctx.fillStyle = "#05050a";
	ctx.fillRect(0, 0, fallbackCanvas.width, fallbackCanvas.height);

	let y = 60;
	ctx.font = "16px sans-serif";
	data.towers.forEach((tower) => {
		ctx.fillStyle = "#e4c773";
		ctx.fillText(tower.building_label, 40, y);
		y += 24;
		tower.floors.forEach((floor) => {
			let x = 60;
			floor.units.forEach((unit) => {
				ctx.fillStyle = `#${(STATUS_COLORS[unit.status] || 0x888888).toString(16).padStart(6, "0")}`;
				ctx.fillRect(x, y, 28, 20);
				x += 34;
			});
			y += 28;
		});
		y += 16;
	});
	ctx.fillStyle = "#9b9a96";
	ctx.fillText("WebGL is unavailable — showing a simplified 2D layout.", 40, fallbackCanvas.height - 30);
}

async function main() {
	const [data, version] = await Promise.all([
		fetchJSON("prime_estate.services.explorer.get_explorer_data", { slug }),
		fetchJSON("prime_estate.services.explorer.get_version", { slug }),
	]);
	loadingEl.classList.add("hidden");

	if (!hasWebGL()) {
		renderFallback(data);
		return;
	}
	const explorer = new Explorer(data, version);
	window.__peExplorer = explorer;

	// Phase 6d's QR codes link here with `?unit=<unit_code>` (plus
	// `&contract=<name>` once the unit has a submitted Sale Contract) -- open
	// straight to that unit's panel rather than leaving the scan land on a
	// bare, unopened explorer. Both endpoints are guest-safe and already
	// return a clean "nothing to show" shape (get_unit throws 404,
	// get_contract_status returns null) for a stale/bad param, so a scan of
	// an old QR just shows the explorer with nothing extra, never an error.
	const params = new URLSearchParams(window.location.search);
	const unitCode = params.get("unit");
	if (unitCode) {
		const contractName = params.get("contract");
		Promise.all([
			fetchJSON("prime_estate.services.explorer.get_unit", { unit_code: unitCode }),
			contractName
				? fetchJSON("prime_estate.services.unit_qr.get_contract_status", { contract: contractName }).catch(() => null)
				: Promise.resolve(null),
		])
			.then(([unit, contract]) => explorer.showUnit(unit, contract))
			.catch((err) => console.error(err));
	}
}

main().catch((err) => {
	loadingEl.textContent = "Could not load the explorer.";
	console.error(err);
});
