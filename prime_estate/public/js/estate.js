/* Prime Estate — public site interactions: glass nav, reveal-on-scroll, gallery filters + lightbox.
 * No dependencies. Respects prefers-reduced-motion. */
(function () {
	"use strict";

	const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

	// ---- nav becomes frosted glass after the hero
	const nav = document.querySelector(".pe-nav");
	if (nav) {
		const onScroll = () => nav.classList.toggle("is-scrolled", window.scrollY > 40);
		onScroll();
		window.addEventListener("scroll", onScroll, { passive: true });
	}

	// ---- staggered reveal
	const groups = document.querySelectorAll("[data-reveal-group]");
	groups.forEach((group) => {
		Array.from(group.children).forEach((el, i) => {
			el.classList.add("pe-reveal");
			el.style.setProperty("--pe-i", Math.min(i, 10));
		});
	});
	const revealables = document.querySelectorAll(".pe-reveal");
	if (reduce || !("IntersectionObserver" in window)) {
		revealables.forEach((el) => el.classList.add("is-in"));
	} else {
		const io = new IntersectionObserver(
			(entries) => {
				entries.forEach((e) => {
					if (e.isIntersecting) {
						e.target.classList.add("is-in");
						io.unobserve(e.target);
					}
				});
			},
			{ rootMargin: "0px 0px -8% 0px", threshold: 0.08 }
		);
		revealables.forEach((el) => io.observe(el));
	}

	// ---- availability bars grow in
	document.querySelectorAll(".pe-bar span[data-w]").forEach((bar) => {
		const w = bar.getAttribute("data-w") + "%";
		if (reduce) { bar.style.width = w; return; }
		bar.style.width = "0%";
		bar.style.transition = "width 1.1s cubic-bezier(.22,.61,.36,1)";
		const io = new IntersectionObserver((entries) => {
			if (entries[0].isIntersecting) { bar.style.width = w; io.disconnect(); }
		});
		io.observe(bar);
	});

	// ---- gallery filters
	const filterBar = document.querySelector("[data-gallery-filters]");
	const tiles = Array.from(document.querySelectorAll(".pe-tile"));
	if (filterBar) {
		filterBar.addEventListener("click", (ev) => {
			const btn = ev.target.closest("button[data-filter]");
			if (!btn) return;
			const value = btn.getAttribute("data-filter");
			filterBar.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
			tiles.forEach((t) => {
				const match = value === "all" || (t.getAttribute("data-group") || "").split(" ").includes(value);
				t.classList.toggle("is-hidden", !match);
			});
		});
	}

	// ---- lightbox
	const lb = document.querySelector(".pe-lightbox");
	if (lb && tiles.length) {
		const img = lb.querySelector("img");
		const cap = lb.querySelector("figcaption");
		let index = 0;
		let lastFocus = null;
		const visible = () => tiles.filter((t) => !t.classList.contains("is-hidden"));
		const show = (i) => {
			const list = visible();
			if (!list.length) return;
			index = (i + list.length) % list.length;
			const t = list[index];
			img.src = t.getAttribute("data-full");
			img.alt = t.getAttribute("data-title") || "";
			cap.textContent = [t.getAttribute("data-title"), t.getAttribute("data-ai") ? "Artist's impression" : ""]
				.filter(Boolean).join(" · ");
		};
		const open = (t) => {
			lastFocus = document.activeElement;
			show(visible().indexOf(t));
			lb.classList.add("is-open");
			lb.setAttribute("aria-hidden", "false");
			document.body.style.overflow = "hidden";
			lb.querySelector(".pe-lb-close").focus();
		};
		const close = () => {
			lb.classList.remove("is-open");
			lb.setAttribute("aria-hidden", "true");
			document.body.style.overflow = "";
			if (lastFocus) lastFocus.focus();
		};
		tiles.forEach((t) => t.addEventListener("click", () => open(t)));
		lb.querySelector(".pe-lb-close").addEventListener("click", close);
		lb.querySelector(".pe-lb-prev").addEventListener("click", () => show(index - 1));
		lb.querySelector(".pe-lb-next").addEventListener("click", () => show(index + 1));
		lb.addEventListener("click", (e) => { if (e.target === lb) close(); });
		document.addEventListener("keydown", (e) => {
			if (!lb.classList.contains("is-open")) return;
			if (e.key === "Escape") close();
			if (e.key === "ArrowLeft") show(index - 1);
			if (e.key === "ArrowRight") show(index + 1);
		});
	}
})();
