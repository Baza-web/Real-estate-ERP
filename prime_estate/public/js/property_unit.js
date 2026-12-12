// Phase 4d: walkthrough video + photo gallery dashboard block on the
// Property Unit form. Desk-only; no change to what guests/buyers see.
frappe.ui.form.on("Property Unit", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}
		frappe.call({
			method: "prime_estate.services.unit_media.get_unit_media",
			args: { property_unit: frm.doc.name },
			callback(r) {
				const media = r.message || { videos: [], photos: [] };
				if (!media.videos.length && !media.photos.length) {
					return;
				}
				frm.dashboard.add_section(
					build_media_html(media),
					__("Walkthrough & Photos"),
				);
			},
		});

		// Phase 6d: same "Generate" + reload idiom as Commission Entry's
		// Approve/Mark Paid buttons. The field itself (qr_code, Attach
		// Image) renders the result -- nothing custom to draw here.
		// Phase 9d: it used to succeed silently (only the field reload as
		// feedback) unlike every other button on this form -- add a toast.
		frm.add_custom_button(__("Generate QR Code"), () => {
			frappe.call({
				method: "prime_estate.services.unit_qr.generate_unit_qr",
				args: { unit: frm.doc.name },
				freeze: true,
				callback(r) {
					if (!r.message) {
						frappe.msgprint(
							__(
								"This unit's project isn't published/Explorer-enabled yet (or the unit itself is inactive), so no QR code was generated.",
							),
						);
						return;
					}
					frappe.show_alert({ message: __("QR code generated."), indicator: "green" });
					frm.reload_doc();
				},
			});
		});
	},
});

function build_media_html(media) {
	const videos_html = media.videos
		.map((video) => `<div class="pe-desk-media-videos">${embed_for(video.video_url)}</div>`)
		.join("");
	const photos_html = media.photos.length
		? `<div class="pe-desk-media-photos">${media.photos
				.map(
					(photo) =>
						`<img src="${frappe.utils.escape_html(photo.image)}" class="pe-desk-media-photo">`,
				)
				.join("")}</div>`
		: "";
	return `<div>${videos_html}${photos_html}</div>`;
}

function embed_for(video_url) {
	if (!video_url) {
		return "";
	}
	const youtube_id = extract_youtube_id(video_url);
	if (youtube_id) {
		return `<iframe src="https://www.youtube.com/embed/${youtube_id}" frameborder="0" allowfullscreen class="pe-desk-media-video-frame"></iframe>`;
	}
	if (/\.(mp4|webm|ogg)(\?.*)?$/i.test(video_url)) {
		return `<video src="${frappe.utils.escape_html(video_url)}" controls class="pe-desk-media-video-frame"></video>`;
	}
	return `<a href="${frappe.utils.escape_html(video_url)}" target="_blank" rel="noopener">${__("Open walkthrough video")}</a>`;
}

function extract_youtube_id(url) {
	const match = url.match(
		/(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([\w-]{11})/,
	);
	return match ? match[1] : null;
}
