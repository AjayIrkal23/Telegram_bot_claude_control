"""16: girni's LANG=en_IN (a UTF-8 locale without "UTF-8" in its name) with and without tmux -u."""
from h import *

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
new("u"); time.sleep(0.4)
keys("u", "printf '\\u250c\\u2500\\u2510\\n'", "Enter"); time.sleep(0.4)
for flags in ((), ("-u",)):
    c = Client("u", flags=flags, env={"HOME": HOME, "PATH": "/usr/bin:/bin", "TERM": "xterm-256color", "LANG": "en_IN"})
    print(f"  client LANG=en_IN, flags {flags}: box drawing reaches the terminal: {'┌─┐' in c.read(1.5).decode(errors='replace')}")
    c.close()
done()
