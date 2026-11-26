# skills

[Русская версия](README.md)

Battle-tested Agent Skills, written and refined while using them for real. Works with [Hermes](https://github.com/NousResearch/hermes-agent), Claude Code, Codex and any agent that reads `SKILL.md` files (YAML frontmatter with `name` and `description`).

## Skills

### `browser/` - general browser automation, any site

- **`browser-data-extraction`** - dump every DOM leaf-text node instead of fighting selectors or screenshots; drive React/Angular apps with real input events; iterate over many URL variants reliably.
- **`web-checkout`** - the shape of any online purchase flow: multi-step forms, payment pages, declining upsells, verifying that a click actually did something. Full pitfalls list: shadow DOM, Angular/Zone.js clicks, cross-origin payment iframes, anti-bot walls, social-login popups, download interception via CDP.

### `travel/` - airlines, built on top of `browser/`

- **`aeroflot-booking`** - buying a ticket on aeroflot.ru end to end, including the seat map decoded from CSS classes. Ships with `scripts/aeroflot_helpers.py`.
- **`airline-online-check-in`** - checking in on an already-bought ticket. Carrier notes under `references/` (Aeroflot, Bangkok Airways).

### `finance/` - taxes and money admin

- **`georgia-small-business-tax`** - monthly Georgian small-business (1%) tax declaration on rs.ge, done by a browser agent. You provide the SMS code and the final go-ahead; the agent never moves money.

### `video/` - video and YouTube

- **`youtube-upload`** - upload videos and Shorts to YouTube from the terminal through the official API, no third-party libraries. The agent walks a non-technical person through Google Cloud setup, gets a token that does not die every 7 days, uploads one video or a whole batch from a table with scheduled publishing, sets thumbnails, edits titles. Covers the real-life pitfalls (wrong channel, "app not verified", auto-captions) and quota saving. Scripts `yt_auth.py` and `yt_api.py`.

## How to use

Copy a skill folder into your agent's skills directory (`~/.claude/skills/`, `~/.hermes/skills/`, ...) or hand the `SKILL.md` to your agent. Browser skills assume a CDP-driven Chrome and a vault-style mechanism for secrets; adapt the exact tool calls to your harness, the techniques transfer.

## What is not here

Anything tied to one person's accounts, personal data or private infrastructure.

## License

MIT - see [LICENSE](LICENSE).
