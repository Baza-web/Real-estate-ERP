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
		frm.add_custom_button(__("Generate QR Code"), () => {
			frappe.call({
				method: "prime_estate.services.unit_qr.generate_unit_qr",
				args: { unit: frm.doc.name },
				callback(r) {
					if (!r.message) {
						frappe.msgprint(
							__(
								"This unit's project isn't published/Explorer-enabled yet (or the unit itself is inactive), so no QR code was generated.",
							),
						);
						return;
					}
					frm.reload_doc();
				},
			});
		});
	},
});

const VIDEO_FRAME_STYLE =
	"width:100%;max-width:480px;height:270px;border-radius:6px;display:block;";

function build_media_html(media) {
	const videos_html = media.videos
		.map((video) => `<div style="margin-bottom:10px;">${embed_for(video.video_url)}</div>`)
		.join("");
	const photos_html = media.photos.length
		? `<div style="display:flex;flex-wrap:wrap;gap:8px;">${media.photos
				.map(
					(photo) =>
						`<img src="${frappe.utils.escape_html(photo.image)}" style="width:110px;height:80px;object-fit:cover;border-radius:6px;">`,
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
		return `<iframe src="https://www.youtube.com/embed/${youtube_id}" frameborder="0" allowfullscreen style="${VIDEO_FRAME_STYLE}"></iframe>`;
	}
	if (/\.(mp4|webm|ogg)(\?.*)?$/i.test(video_url)) {
		return `<video src="${frappe.utils.escape_html(video_url)}" controls style="${VIDEO_FRAME_STYLE}"></video>`;
	}
	return `<a href="${frappe.utils.escape_html(video_url)}" target="_blank" rel="noopener">${__("Open walkthrough video")}</a>`;
}

function extract_youtube_id(url) {
	const match = url.match(
		/(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([\w-]{11})/,
	);
	return match ? match[1] : null;
}
