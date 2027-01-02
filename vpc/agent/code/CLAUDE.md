# `vpc/agent/code/`: what the editor asks of the PC

`areas/code.py` joins the parts. Contracts 23 has the messages, security.md 4 the rule: **the editor runs nothing that a folder brings along.**

## Decisions and traps

- **git is called in `git.py` and nowhere else.** `status` runs the filters that a repository names in its own settings. They are switched off one by one, with `--config-env` and not with `-c`: git cuts `-c` at
  the first "=", and a filter whose name holds one would run. `diff`, `log -p` and everything that writes stay out: they start further programs (`textconv`, hooks).
- **Three more ways to a program that a repository can name**: the settings of a submodule (`--ignore-submodules=dirty`), a partial clone that fetches (`GIT_NO_LAZY_FETCH`, `GIT_ALLOW_PROTOCOL=none`), and
  `lfs.extension.*`, which the user's own git-lfs would run (then his filter goes off too). `test_code_harmless.py` has a repository for each.
- **What git has started can outlive git**, so `_call` ends the whole group after every call, also a good one. A guard in the same group (`_WATCHED`) does it two seconds after the limit when the agent or the search was
  killed and cannot. `timeout` is no way: that of Ubuntu 26.04 (uutils) ends git alone and leaves its children. `test_code_left.py` counts real processes.
- **`GIT_OPTIONAL_LOCKS=0`**: without it a look at the status takes the lock of the index, and a commit of Claude in that moment fails.
- **The search is a program of its own** (`python -I -B search.py`), because a regular expression can run for ever and a thread cannot be stopped. It ends itself after 20 s; "Stop" cancels its job.
- **`col` and `len` count as JavaScript does** (UTF-16), or the mark stands beside the word after an emoji. The search takes the mark at the beginning off first, as the page does.
- **A project root is found by where folders lead** (`project.py`): girni's `~/CODE_FILES` is a link into `~/Documents`, and both are roots. The names of `projects.list_projects` cannot say that.
- **An expression gets one line at a time** (`search.hits`). Over the whole text one that looks ahead or behind (`\}(?!\s*else)`) sees the next line and misses places. Only a plain text is first looked for in the whole file, for speed.
- **A pipe is not even opened**, not to look at it either: a program that waits at it would be woken up and end by SIGPIPE. So `stat` stands before every `open` here.
- **What goes out is measured as JSON writes it** (`ROOM` in `names.py`, `search.py`, `text.py`): some signs take six letters, and an answer that is too long does not come at all; one too long for the topic `jobs` hides every job.
- **A repository inside is one commit for git**: `code.diff` says of it what `git diff` says ("Subproject commit …"), from `ls-tree`, `ls-files` and `rev-parse`, which start nothing.
- **`secret` is wider than contracts 23.1 words it**: every `*.env` (his deployment variables are `server.env`, `coolify-all.env`), `.envrc`, copies of env files and settings (`server.env.bak`, `app.yaml~`), a
  settings entry after `{` or `,` (JSON in one line), a YAML block, and `user:password@` in an address. A value that is only a version number (`"cookie": "^0.7.2"` in a `package.json`) is none, but a number without a dot stays one.
- **A sum is kept only when the last change is 2 s old** (`watch.py`): two changes in one tick of the disk's clock look the same.
- Saving is `common/files.write`: it alone knows how a file is replaced without losing what somebody wrote in the same moment.
