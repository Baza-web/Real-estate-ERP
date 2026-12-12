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

	// Phase 9a: the public enquiry form on /projects/<slug>. frappe.call isn't
	// available on website pages in this build (frappe-web.bundle.js never
	// imports frappe/request.js) -- explorer.bundle.js already established
	// the plain-fetch-against-/api/method/ pattern for guest pages, this
	// follows the same one, just a POST instead of a GET. frappe.csrf_token
	// is still set globally on every rendered page regardless (see
	// frappe/website/page_renderers/base_template_page.py), guest sessions
	// included, so it's sent the same way frappe.call itself would send it.
	var enquiryForm = document.querySelector(".pe-enquiry-form");
	if (enquiryForm) {
		var statusEl = enquiryForm.querySelector(".pe-form-status");
		var submitBtn = enquiryForm.querySelector(".pe-btn-submit");

		function firstServerMessage(body) {
			try {
				var messages = JSON.parse(body._server_messages || "[]");
				var first = JSON.parse(messages[0]);
				return first.message;
			} catch {
				return null;
			}
		}

		enquiryForm.addEventListener("submit", function (event) {
			event.preventDefault();
			var formData = new FormData(enquiryForm);
			statusEl.textContent = "";
			statusEl.classList.remove("pe-form-status-error", "pe-form-status-ok");
			submitBtn.disabled = true;

			fetch("/api/method/prime_estate.services.leads.submit_enquiry", {
				method: "POST",
				headers: {
					"Content-Type": "application/json",
					Accept: "application/json",
					"X-Frappe-CSRF-Token": window.frappe && window.frappe.csrf_token,
				},
				body: JSON.stringify({
					project: enquiryForm.dataset.project,
					prospect_name: formData.get("prospect_name"),
					phone: formData.get("phone"),
					email: formData.get("email"),
					preferred_date: formData.get("preferred_date"),
					message: formData.get("message"),
				}),
			})
				.then(function (res) {
					return res.json().then(function (body) {
						return { ok: res.ok, body: body };
					});
				})
				.then(function (result) {
					submitBtn.disabled = false;
					if (!result.ok) {
						statusEl.classList.add("pe-form-status-error");
						statusEl.textContent =
							firstServerMessage(result.body) ||
							"Something went wrong. Please try again, or call us directly.";
						return;
					}
					enquiryForm.reset();
					statusEl.classList.add("pe-form-status-ok");
					statusEl.textContent = "Thanks -- we've received your request and will call you soon.";
				})
				.catch(function () {
					submitBtn.disabled = false;
					statusEl.classList.add("pe-form-status-error");
					statusEl.textContent = "Something went wrong. Please check your connection and try again.";
				});
		});
	}
})();
