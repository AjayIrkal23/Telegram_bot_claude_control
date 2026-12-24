# The icon set of Docketrun Assist ("The switch", chosen by the owner on 23 December 2026)

Everything here is written by `design/src/final.py`; change the shape there and run it again.

| File | Where it goes |
|---|---|
| `icon.svg`, `icon-192.png`, `icon-512.png` | `vpc/web/public/icons/`; manifest, purpose `any`; the offline page; the page "Install" |
| `maskable-512.png` | `public/icons/`; manifest, purpose `maskable` (the mark stays inside the safe circle) |
| `apple-180.png` | `public/icons/`; `apple-touch-icon` (full square, iOS cuts the corners itself) |
| `favicon.svg` | `public/icons/`; `<link rel="icon" type="image/svg+xml">`; blue on a light tab, white on a dark one. Today the pages link `icon.svg` there |
| `favicon-32.png`, `favicon-16.png` | the same for browsers that take no SVG, with `sizes` |
| `badge-96.png` | `public/icons/`; `badge` of a notification, white on nothing |
| `mercy-192.png`, `girni-192.png` | `public/icons/`; `icon` of a notification of this PC, shortcut in the manifest |
| `screen-192.png`, `terminal-192.png` | `public/icons/`; shortcuts in the manifest |
| `telegram-640.png` | the bot's picture; he sets it himself in BotFather (`/setuserpic`), or the bot does with `setMyProfilePhoto` |
| `telegram-about.png` | the picture above "What can this bot do?" in an empty chat, 640 x 360; set in BotFather |
| `mark-light.svg`, `mark-dark.svg` | the mark alone, inside the app: sidebar, title of Home, first start |
| `mark-off.svg` | the same switch in its off position; only for the start (it slides to on) and the page "does not answer" |
| `name-light.svg`, `name-dark.svg`, `.png` | the mark with the name, for a page, a document, a message |

The names are those of contracts 20.1, so the files replace the ones in `public/icons/`. `scripts/prebuild.mjs` draws the PNGs itself from
`icon.svg` whenever that changes: this `icon.svg` fits it (`<g id="marks">`, `rx="116"`). Two places in that script have to follow: `BADGE` is
the old sign of the two marks and becomes the content of `badge.svg`, and the insets (0.79 and 0.9) become 0.89 for both.

Rules: blue `#2E50A0` on light, white on dark or on blue, never iris or saffron, because those say which PC it is. Free space around the
mark: a quarter of its height. Below 24 px use `favicon.svg`, whose hole is larger. No shadow, no gradient, no outline.
