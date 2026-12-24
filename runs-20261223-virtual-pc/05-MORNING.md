# For the report in the morning

Everything here needs his word. Put it into one numbered list with one-word answers, plain words, recommendation first. The locks read "1 yes 2 yes".

## Go live (prepared, tested, waiting only for his yes)

1. **New bot panel on both PCs.** Prepared in `~/.cache/bot-next` (see `01-STATE.md`, block 02:32). After his yes: copy, `./deploy.sh`, look at both journals. A minute.
2. **Push agentic-mercy 6.0.6 to GitHub** (8 commits on `main` after `26307d9`), then start the checks by hand (`gh workflow run ci.yml`), then the release, then the update on girni
   (`cd ~/agentic-mercy && git pull --ff-only && ./install.sh --headless`). **girni still runs 6.0.3, where "dont deploy" opens the lock**, and strangers who use the public package have the same fault:
   that is why this one is worth a quick yes.
3. Virtual PC: install it on girni; create the app `pc.docketrun.in` on the Docketrun Coolify; commit and push of the bot's repository ("Yess after the virtual pc"). Only when it is built and
   reviewed.

4. **Commit, push and deploy the security updates of the apps**, `dandi-hearing` first (patients' names and phone numbers can be read), then SMS-2, coke people, coke oven, EMS. All are tested and lie
   uncommitted on this PC: `~/.claude/runs/20261222-mercy-overhaul/security-round2.md`. Only the files of the update are committed, his own unfinished changes stay (section 3 there).

## Only he can decide

See `03-DECISIONS.md`, section 6: PIN for girni and a new one for mercy, CAA entry, disk password of mercy after a restart, faster way for the screen, Traefik version, launch bot, GitHub login of
girni without the right to delete repositories, other remote programs that stand open.

## To tell him plainly

- The GitHub login was cancelled on both PCs by my mistake in the night (told, repaired with him).
- The PIN hash was on girni for about half an hour, readable only for the office login; removed, and girni gets a PIN of its own.
- **Two serious faults in my locks, live from the evening until 06:33 and 06:51:** "do not deploy it" and "dont deploy" opened the lock, and "push all the changes to dev" opened production too. Found by my own
  helpers. In the 430 real gated commands of the last 15 days neither changed anything. Repaired on mercy (6.0.5, 6.0.6), not on girni.
- The page "before and after" said that Macs install; corrected.
- What is impossible: mercy does not come back by itself after a restart (disk password), girni has no Wi-Fi, Bluetooth, sound or camera, Alt+Tab and the like do not reach the PC from inside
  Telegram (buttons do it, or the normal browser).
- **Admin password of the infra-ai Coolify server** was printed into a transcript on this PC by one of B3's scripts on 23 December (and stood in plain text in a command of an earlier session): recommend that
  he changes it. Told him at 08:56.
- **Decision 18:** may a test account be made in Telegram's own test environment, so that the real Telegram Web and Desktop can be checked without his account? Default no.
