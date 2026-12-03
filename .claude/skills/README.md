# Creative hub skills

Project-level Claude Code skills for Reality Flow's marketing/content work
(the "creative hub"). These are reference instruction sets only -- no app
code, no doctypes. Installed as a quick, low-risk starting point; a proper
Creative Hub module inside `prime_estate` (campaigns, content calendar,
asset tracking tied to Development Projects) is a separate, later phase.

## Sources

- `social-media-skills/` content/strategy/platform skills (everything in
  this directory except `last30days` and the ones listed below) --
  from https://github.com/social-media-skills/skills.git (MIT). 106 skills:
  brand voice, content planning, writing formats (hooks, captions,
  carousels, before/after, infographics), video scripts, per-platform
  publishing (Instagram/Facebook/YouTube/LinkedIn/TikTok), lead-gen/funnels,
  analytics. No external API keys needed. One skill, `scheduling-and-queue`,
  can post/schedule/delete via a third-party MCP tool (WoopSocial) but is
  explicitly written to never act without the user's confirmation first.

- `last30days/` -- from https://github.com/mvanhorn/last30days-skill.git
  (MIT). Research/trend-scouting: searches Reddit, X, YouTube, TikTok,
  Instagram, HN, etc. for a topic over the last 30 days and ranks findings
  by real engagement. Works keyless for Reddit/HN/GitHub/Polymarket;
  optional env vars (SCRAPECREATORS_API_KEY, OPENAI_API_KEY, etc.) unlock
  more sources. Only the `skills/last30days` folder was copied -- the
  upstream repo's `.claude-plugin/hooks.json` (a Stop hook that
  auto-captures a brief on every turn) was deliberately NOT wired up here,
  so this skill only runs when explicitly invoked.

- `scrapecreators-api/`, `competitor-social-research/`,
  `ad-library-teardown/`, `trend-discovery/`, `outlier-post-finder/`,
  `influencer-prospecting/`, `scrapecreators-audience-research/` (renamed
  from upstream `audience-research` to avoid colliding with the
  social-media-skills one of the same name), `social-listening-brief/`,
  `product-demand-research/`, `creator-profile-teardown/`,
  `content-repurposing/`, `comment-mining/`, `transcript-intelligence/` --
  from https://github.com/ScrapeCreators/social-media-research-skills.git.
  Competitor/ad/trend/audience research across 27+ platforms via the
  ScrapeCreators REST API. **Inert without a paid API key** -- every one of
  these skills needs `SCRAPECREATORS_API_KEY` set to actually fetch data;
  without it they're just documentation. Get a key at
  https://scrapecreators.com if this research is wanted.

## Not installed

`krillinai/OpenCreator` is not a Claude Code skill -- it's a full
standalone Electron/daemon app built on OpenAI's Codex CLI (not Claude),
needing its own LLM and media-generation API keys. It can't be "installed"
as a skill here; if its ideas (AI-generated property videos/thumbnails/
social posts) are wanted, that would mean building Claude-native equivalents
separately, not reusing its code.
