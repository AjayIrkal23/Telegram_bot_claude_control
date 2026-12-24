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
- **`col` and `len` count as JavaScript does** (UTF-16), or the mark stands beside the word after an emoji.
- **A sum is kept only when the last change is 2 s old** (`watch.py`): two changes in one tick of the disk's clock look the same.
- Saving is `common/files.write`: it alone knows how a file is replaced without losing what somebody wrote in the same moment.
