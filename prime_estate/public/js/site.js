(function () {
	"use strict";

	document.querySelectorAll(".pe-nav").forEach(function (nav) {
		var toggle = nav.querySelector(".pe-nav-toggle");
		if (!toggle) return;
		toggle.addEventListener("click", function () {
			nav.classList.toggle("pe-nav-open");
		});
	});

	var revealTargets = document.querySelectorAll(".pe-reveal");
	if (!revealTargets.length) return;

	if (!("IntersectionObserver" in window)) {
		revealTargets.forEach(function (el) {
			el.classList.add("pe-in-view");
		});
		return;
	}

	var observer = new IntersectionObserver(
		function (entries) {
			entries.forEach(function (entry) {
				if (entry.isIntersecting) {
					entry.target.classList.add("pe-in-view");
					observer.unobserve(entry.target);
				}
			});
		},
		{ threshold: 0.15 }
	);

	revealTargets.forEach(function (el) {
		observer.observe(el);
	});
})();
