# Where the material comes from

## Goes into the app

| Files | What | Licence |
|---|---|---|
| `fonts/hanken.woff2` | Hanken Grotesk, everything that is read | OFL 1.1 |
| `fonts/iosevka-400.woff2`, `-500`, `-700` | Iosevka, terminal, code, paths and columns of figures | OFL 1.1 |
| `fonts/iosevka-zero-400.woff2`, `-500` | Iosevka's own zero without a slash, cut by `src/zero.py` | OFL 1.1 |
| `fonts/cells.woff2` | dots, arrows and ticks one cell wide, cut from Commit Mono | OFL 1.1 |
| `fonts/signs.woff2` | signs of Claude Code that Iosevka lacks, cut from Ioskeley Mono | OFL 1.1 |
| `trace.webp`, `grain.png` | the grey trace behind a page, and the grain that keeps it free of bars; drawn by `src/walls.py` | own work |
| `../signs/*.svg`, `*-192.png` | signs of the two PCs and of the shortcuts; drawn by `src/signs.py`, turned into PNG by `src/signs.mjs` | own work |

The OFL asks that its text travels with the fonts: `src/styles/fonts/LICENSE.txt` of the core has to name these four faces.

## Only for the drafts

| Files | What | Licence |
|---|---|---|
| `fonts/figtree.woff2`, `mona.woff2`, `commit-*`, `ioskeley-*`, `iosevka-zero-700.woff2` | the directions that were not chosen, and one weight that the app does not use | OFL 1.1 |
| `fonts/ubuntu-sans*.woff2` | the made-up desktops | Ubuntu Font Licence |
| `wall-*.jpg`, `blur-*.webp`, `day-*.webp` | wallpapers and grounds of the first three directions, drawn by `src/walls.py` | own work |
| `desk-*.webp` | made-up desktops from `src/desks.mjs`; no picture of his real screens | own work |

The icons are Tabler's (MIT), read from the app's own packages. All names of files, figures and terminal lines in the drafts are examples.

To build again, in `src/`: `node build.mjs`, `node shots.mjs [part of a name] [--measure] [--everything]`, then `python3 contrast.py <folder of the measurements>`.
`shots.mjs` waits until 4 GB are free, starts one browser and ends it.
