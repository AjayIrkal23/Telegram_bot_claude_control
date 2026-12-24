# For every builder of a package of the virtual PC

**Read first, in this order**

1. `/home/mercy/.claude/runs/20261223-virtual-pc/spec/SPEC.md`: sections 1, 3, 4, 6 to 9, then in the "Detailed Implementation Plan" the "Rules for every package" and the entry of your package.
   That entry is your brief: goal, files, what others rely on, checks.
2. The sections of `contracts.md` that your entry names, and `security.md`. Names, fields, ids, levels, texts and paths there are fixed, because others build against them at the same time.
3. The report of the shared code, `/home/mercy/.claude/runs/20261223-virtual-pc/build-run/P0.md`: what it offers, how it read unclear places of the contracts, and its requests to your package.
4. Trial code and measurements in `/home/mercy/.claude/runs/20261223-virtual-pc/study/` and `research/`, where the specification points to them. Nothing in them overrides it.

**The specification** is final. The lead alone changes `contracts.md`; when that touches you, you hear it from the lead.

**From the finished packages** (reports `P0.md`, `P2.md`, `P4.md`, `P6.md` in this folder): how a test calls one handler or one verb stands there. Terminals and screens end with their rpc connection, so
the app fetches a new ticket after a reconnect. The `restore` of `ctx.guard` is a function at the top of a module. Nothing in an area may block the event loop: it would stop every other area.

**The app is called "Docketrun Assist"** (his word of 23 December); internal names (`vpc`) stay.

**Where:** the repository `/home/mercy/.cache/bot-next`. Change only the files of your package; others work in the same tree. No commit, no stash, no checkout, no reset. What has to change
outside goes into your report as a request.

**The machine:** another session (infra-ai) uses this PC heavily. One heavy command at a time, few workers, and wait while less than 6 GB of memory are free (`free -m`, column available). Nothing stays
running after a command. Never touch the tmux server `claude-rc`, girni, the Docketrun server, a real network setting, sound, display, power, a service or a package.

**State since 23 December, 07:05:** the new chat panel is live on both PCs (his yes), so where the specification still says that it waits, it does not.

**Quality:** tests that fail without the code; what is safety gets broken on purpose in a scratch copy to see that a test catches it. Source files at most 250 lines, one responsibility each. Look up
the current documentation of a library (context7) before you use an API you are not sure of.

**Report:** `/home/mercy/.claude/runs/20261223-virtual-pc/build-run/<package id>.md`. Its first line is exactly `status: done`, `status: partly` or `status: blocked`. Below it: what you built and why
so, the files, each command with its result, doubts, requests to other packages. When a contract is wrong, unclear or cannot be built, do not change it quietly: take the reading that is safer for the
owner, write it under "Contract", and tell the lead. Return the same in at most 200 words.

**Production, no demo** (his words: "The app should be straight fully working production app"): no placeholder, no sample data outside tests, no button without its function, no "coming soon", no part that
only looks finished. What cannot be done on a PC is absent or greyed with the reason. What you could not finish stands in the first line of your report as `status: partly`, never only in the text.

**Memory:** all Claude commands share one group (13 GB until 22:00, then 10; `memory.max` and `memory.current` in
`/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/claude-code-bash`), and infra-ai works in it too: start anything above 1 GB only when 4 GB are left there, one at a time, and end it at once.
Two builds of Vite at the same time refuse each other (`fit.mjs`, `look.mjs`): wait a little and try again.

**Design:** the look is final since 12:16: "Workbench" in the run folder's `design2/` (`DESIGN-APP.md`, `tokens.css`, `code.css`, `pages/w-*.html`, `send/workbench*.jpg`). P6 puts tokens, fonts, shell, Home and kit into
the core right now, step by step, so colours, sizes and the frame around your pages change while you work; that is meant. Build with the tokens and the kit only. The design pass over every page is P17's.

**Web packages:** `vpc/web/KIT.md` first. `./check.sh <area>` and `node scripts/fit.mjs <area>` with `VPC_AT_ONCE=1`. The app wears its own look in Telegram too. On screen nothing may say "root", "terminal", "Super" or a path
of Ubuntu in a way that could not be another word for a PC with another system later (Windows follows): take such words from one place of your area.

**`/tmp` is memory on this PC** and counts in the shared group: anything above 50 MB (browser profiles, builds, copies of the tree, recordings) goes to a folder of your own in `~/.cache/assist-work/<P>/` and is
removed when you are done.

**X11 tests of the screen** need `VPC_XVFB=~/.cache/vpc-xvfb/usr/bin/Xvfb`; without it they skip, and a skipped test proves nothing.

**Processor:** the PC has 16 threads, crashed once under too much load, and other work with a deadline runs on it. Never make load on purpose beyond 4 loops at `nice -n 19` for two minutes, and tell the lead before. At most 2 test
workers, one heavy command at a time; look at `uptime` first and wait while the load is above 20.

**Since 24 December, 13:55:** the PC was off from 23 December 14:48. `/tmp` is empty, your files are as they were at 14:20. The shared group of all Claude commands has 10 GB again. mercy stands in another network and does
not reach girni (192.168.29.133): try nothing there.
