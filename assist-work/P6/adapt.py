"""The areas' tests and scenes after the new question (title, text and a button that says what happens).   python3 adapt.py <vpc/web> [--write]

The same mechanical change everywhere: "Yes" becomes sayYes(), "Hold to confirm" becomes /^Hold/, and a sentence that was one element is read with askedText().
"""
import difflib
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1]) / 'src/areas'
write = '--write' in sys.argv

# The sentence as the test has it now -> what askedText() has to say.
TEXTS = {
    'network/traffic.test.tsx': [(r'/Turn the firewall on on mercy\? Other PCs then no longer reach: 3000 \(node\), 11434 \(ollama\)\./', None)],
    'code/project.test.tsx': [(r'/Move guard\.py to the trash\? girni empties the trash every 10 minutes\./', r'/^Move guard\.py to the trash on girni\? .*girni empties the trash every 10 minutes\./')],
    'system/processes.test.tsx': [('`End DOCKET-Flask_Application-5001 on girni? ${why}`', '`End DOCKET-Flask_Application-5001 on girni? Colleagues work on girni. ${why}`')],
    'devices/devices.test.tsx': [(r'/Turn Bluetooth off on mercy\? MX Keys stops working\./', None), ("'Forget MX Keys?'", "'Forget MX Keys on mercy?'"),
                                 (r'/Make USB the microphone of mercy\? This changes the pinned one\./', None)],
    'files/folder.test.tsx': [("'Move 2 items to the trash?'", "'Move 2 items to the trash on mercy?'")],
    'overview/overview.test.tsx': [(r'/Lock the screen of girni\? Somebody used it 3 min ago\./', r'/^Lock the screen of girni\? .*Somebody used it 3 min ago\./')],
    'system/services.test.tsx': [("'Restart NetworkManager.service? The connection drops for a few seconds.'", "'Restart NetworkManager.service on mercy? The connection drops for a few seconds.'")],
    'terminal/pane.test.tsx': [("'Close build? What runs in it stops.'", "'Close build on mercy? What runs in it stops.'")],
    'system/logs.test.tsx': [('`Stop cvat_server? ${why}`', '`Stop cvat_server on girni? Colleagues work on girni. ${why}`')],
    'system/power.test.tsx': [(r'/of girni.*Somebody used it 3 min ago\./', None)],
    'network/links.test.tsx': [(r'/Change the address of Home\? New: 192\.168\.1\.20\/24\. It goes back in 60 s/', r'/^Change the address of Home on mercy\? New: 192\.168\.1\.20\/24\. It goes back in 60 s/')],
    'files/actions.test.tsx': [("'Delete 2 items for good?'", "'Delete 2 items for good on mercy?'")],
    'files/places.test.tsx': [("'Move report.pdf to the trash? girni empties the trash every 10 minutes.'", "'Move report.pdf to the trash on girni? Colleagues work on girni. girni empties the trash every 10 minutes.'")],
    'files/transfers/out.test.tsx': [("'Send 2 files to your chat? Telegram keeps a copy of them.'", "'Send 2 files to your chat on mercy? Telegram keeps a copy of them.'"),
                                     ("'Let files from the chat be saved in RLIPL?'", "'Let files from the chat be saved in RLIPL on mercy?'")],
    'claude/github.test.tsx': [("'Log mercy in to GitHub anew? The present login stays until the new one works.'", None)],
    'claude/logins.test.tsx': [("'Log mercy in to another Claude account? The present login stays until the new one works.'", None),
                               ("'Stop the sessions that still use the old account? Their chats end.'", "'Stop the sessions that still use the old account on mercy? Their chats end.'")],
    'claude/sessions.test.tsx': [("'Stop Claude in GO_UDP on mercy? Its chats end, which can take a minute.'", None)],
}

YES = re.compile(r"(?:await press\('Yes'\)|(?:await click\(|fireEvent\.click\()(?:await )?screen\.(?:find|get)ByRole\('button', \{ name: 'Yes' \}\)\))")


def use(text: str, names: list[str], path: pathlib.Path) -> str:
    """Puts what is used now into the import of the core's test tools."""
    names = [name for name in names if re.search(rf'\b{name}\(', text)]
    found = re.search(r"import \{ ([^}]*) \} from '(?:\.\./)+core/testing\.tsx';", text)
    if found:
        inside = [part.strip() for part in found[1].split(',')]
        merged = sorted({*inside, *names}, key=lambda part: (part.startswith('type '), part.lower()))
        return text.replace(found[0], found[0].replace(found[1], ', '.join(merged)))
    if not names:
        return text
    up = '../' * (len(path.relative_to(root).parts) + 0)
    line = f"import {{ {', '.join(names)} }} from '{up}core/testing.tsx';\n"
    last = [m for m in re.finditer(r"^import .*;\n", text, re.M)][-1]
    return text[:last.end()] + line + text[last.end():]


changed = 0
for path in sorted([*root.rglob('*.test.ts*'), *root.rglob('scenes.mjs')]):
    name = str(path.relative_to(root))
    if name.startswith('zz/'):
        continue
    old = text = path.read_text()
    if path.suffix == '.mjs':
        text = re.sub(r"(?:await )?button\(page, 'Hold to confirm'\)", lambda m: m[0].replace("button(page, 'Hold to confirm')", 'held(page)'), text)
        text = text.replace("page.getByRole('button', { name: 'Hold to confirm' })", 'held(page)').replace("press(page, 'Yes')", 'sayYes(page)')
        names = [one for one in ('held', 'sayYes') if re.search(rf'\b{one}\(', text)]
        if text != old:
            found = re.search(r"import \{ ([^}]*) \} from '((?:\.\./)+scripts/scenes\.mjs)';", text)
            if found:
                merged = sorted({*found[1].split(', '), *names})
                text = text.replace(found[0], f"import {{ {', '.join(merged)} }} from '{found[2]}';")
            else:
                head, rest = text.split('\n', 1)
                text = f"{head}\nimport {{ {', '.join(names)} }} from '../../../scripts/scenes.mjs';\n{rest}"
    else:
        text = YES.sub('await sayYes()', text)
        for was, now in TEXTS.get(name, []):
            line = re.search(r'^( *)(?:expect\()?await (?:screen\.findByText|reads)\(' + re.escape(was) + r'\)(?:\)\.toBeTruthy\(\))?;', text, re.M)
            if not line:
                print('NOT FOUND', name, was)
                continue
            says = now or was
            text = text.replace(line[0], f"{line[1]}expect(await askedText()).{'toMatch' if says.startswith('/') else 'toBe'}({says});")
        if text != old:
            text = use(text, ['askedText', 'sayYes'], path)
    if text == old:
        continue
    changed += 1
    sys.stdout.writelines(difflib.unified_diff(old.splitlines(True), text.splitlines(True), name, name, n=0))
    if write:
        path.write_text(text)
print(changed, 'files', 'written' if write else 'would change')
