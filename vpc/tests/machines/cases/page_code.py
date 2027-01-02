"""The editor's rows in the page (ui-code.md 3 to 6), on a repository that each row makes with this Ubuntu's git."""
import re
import secrets
import shlex

from vpc.tests.machines.case import Case, keep, sh, until
from vpc.tests.machines.cases.browser import SIZES, TMUX, browse, clear, row, seen
from vpc.tests.machines.cases.code import mine, repo

GIT_AWAY = "mv /usr/bin/git /usr/bin/git.away"
GIT_BACK = "if [ -e /usr/bin/git.away ]; then mv /usr/bin/git.away /usr/bin/git; fi"


async def project(world, size):
    """A fresh project of its own name, so that nothing that the browser remembers of another run stands in it."""
    await clear(world)
    name = f"page-{size}-{secrets.token_hex(3)}"
    root = await repo(world, name)

    async def claude(file: str, line: str) -> None:
        path = shlex.quote(f"{root}/{file}")
        await mine(world, f"printf '%s\\n' {shlex.quote(line)} | cat - {path} > /tmp/vpc-claude && cat /tmp/vpc-claude > {path}")

    async def said(file: str, pattern: str) -> None:
        async def look():
            return re.search(pattern, await mine(world, f"cat {shlex.quote(f'{root}/{file}')}")) is not None
        await until(f"{pattern!r} in {file}", look, 20, 0.5)

    async def terminal(pattern: str) -> None:
        async def look():
            rc, ids, _ = await world.m.run(f"{TMUX} ls -F '#{{session_name}}'", user="tester")
            return any([re.search(pattern, await seen(world, ident)) for ident in ids.split()])
        await until(f"{pattern!r} in a terminal", look, 20, 0.5)

    return {"root": root, "name": name}, {"claude": claude, "said": said, "terminal": terminal}


HELPERS = r"""
const root = job.args.root;
const editor = page.locator('.cm-content:visible').first();
const start = async (path) => {
  page.on('dialog', (dialog) => dialog.accept());
  await connect();
  await page.evaluate(() => Object.keys(localStorage).filter((key) => key.startsWith('vpc-code')).forEach((key) => localStorage.removeItem(key)));
  await go(path); await unlock();
};
const openFile = async (file) => { await go([job.pc, 'files', 'code', `${root}/${file}`]); await editor.waitFor(); await page.waitForTimeout(800); };
const begin = async (file) => { await start([job.pc, 'files', 'code', `${root}/${file}`]); await editor.waitFor(); await page.waitForTimeout(800); };
const holds = async (words) => page.locator('.cm-content:visible', { hasText: words }).first().waitFor();
const write = async (words) => { await press(editor); await page.keyboard.press('Control+Home'); await page.keyboard.type(words); };
const save = async () => { if (finger) await press(button('Save')); else await page.keyboard.press('Control+s'); };
const side = async (view) => {
  if (finger) await press(page.locator('[data-room]').getByRole('button', { name: /^Files$|files, search and changes$/i }).first());
  else if (!await page.getByRole('tab', { name: 'Search', exact: true }).first().isVisible()) await press(button('Files, search and changes'));
  if (view) await press(page.getByRole('tab', { name: view }).first());
};
const entry = (name) => page.getByRole('treeitem', { name: new RegExp(`^${name.replace('.', '\\.')}`) }).first();
"""

OPEN = HELPERS + r"""
await start([job.pc, 'files', 'at', root]);
await press(page.getByText('a.txt', { exact: true }).first()); await press(page.getByRole('dialog').getByRole('button', { name: 'Edit', exact: true }));
await editor.filter({ hasText: 'the needle here' }).waitFor();
await shot('a text file opened from Files, in the editor');
"""

WRITE = HELPERS + r"""
await begin('a.txt');
await write('// mine\n');
await shot('written and not yet saved');
await save();
await ask('said', 'a.txt', '^// mine\\n');
// On a phone "Saved" alone is not written: the folder stands under the name, and Save is grey.
await (finger ? page.locator('header button:disabled', { hasText: 'Save' }) : page.getByText(/^Saved$/).first()).waitFor();
await shot('saved, and the page says so only now');
"""

FIND = HELPERS + r"""
await begin('a.txt');
if (finger) await press(button('Find in this file')); else { await press(editor); await page.keyboard.press('Control+f'); }
await page.getByLabel('Find', { exact: true }).fill('two');
await press(button('Replace and more'));
await page.getByLabel('Replace with').fill('zwei');
await shot('found, with what takes its place');
await press(button('All'));
await holds('zwei changed');
await press(button('Close'));
await save();
await ask('said', 'a.txt', 'zwei changed');
"""

TABS = HELPERS + r"""
await begin('a.txt');
await openFile('sub/b.ts');
await holds('const x = 1;');
await write('// kept? \n');
if (finger) await side();
await page.getByRole('tab', { name: /a\.txt/ }).first().waitFor();
await shot('two files open, one of them not saved');
await press(button('Close b.ts').first());
await page.getByText('b.ts is not saved').waitFor();
await shot('closing what is not saved asks first');
await press(button('Throw away'));
await page.getByText('b.ts is not saved').waitFor({ state: 'hidden' });
if (await page.getByRole('tab', { name: /b\.ts/ }).count()) throw new Error('the tab of b.ts is still there');
await ask('said', 'sub/b.ts', '^const x = 1;');
"""

TREE = HELPERS + r"""
await begin('a.txt');
await side('Files');
await press(entry('sub'));
await press(entry('b.ts'));
await holds('const x = 1;');
await shot('a file opened from the tree');
"""

SEARCH = HELPERS + r"""
await begin('sub/b.ts');
await side('Search');
await page.getByLabel(`Search in ${job.args.name}`).fill('needle');
await press(button('Search').last());
const found = page.getByRole('listbox', { name: 'Found places' }).getByText(/the/).first();
await found.waitFor();
await shot('the places found');
await press(found);
await holds('the needle here');
await shot('the file at the place found');
"""

GIT = HELPERS + r"""
await begin('a.txt');
await side(/^Changes/);
const changes = page.getByRole('listbox', { name: `Changes in ${job.args.name}` });
await changes.getByText('a.txt').first().waitFor();
await changes.getByText('new.txt').first().waitFor();
await page.getByText('main').first().waitFor();
await shot('the branch and what has changed');
"""

WITHOUT_GIT = HELPERS + r"""
await begin('a.txt');
await side();
await page.getByRole('tab', { name: 'Search', exact: true }).first().waitFor();
if (await page.getByRole('tab', { name: /^Changes/ }).count()) throw new Error('a part about git stands there without git');
await shot('without git that part is not there, all else is');
if (finger) await press(button('Close').last());
await write('// without git\n'); await save();
await ask('said', 'a.txt', 'without git');
"""

DIFF = HELPERS + r"""
await begin('sub/b.ts');
await side(/^Changes/);
await press(page.getByRole('option', { name: /a\.txt/ }).first());
await page.locator('.cm-deletedChunk, .cm-mergeView').first().waitFor();
await page.getByText('two changed').first().waitFor();
await shot('the difference against the last commit');
"""

CHANGED = HELPERS + r"""
await begin('a.txt');
await ask('claude', 'a.txt', '// by Claude');
await holds('// by Claude');
await shot('Claude wrote: the new text is there by itself');
await write('// mine\n');
await ask('claude', 'a.txt', '// by Claude again');
await page.getByText(/was changed on/).first().waitFor();
await shot('changed on the PC under his unsaved text: three ways');
await press(button('Compare'));
await page.getByText(/green is yours/).waitFor();
await shot('both side by side');
await press(page.getByRole('group', { name: /yours and that of/ }).getByRole('button', { name: `Take ${job.pc}'s` }));
await holds('// by Claude again');
if (await page.locator('.cm-content:visible', { hasText: '// mine' }).count()) throw new Error('his text stayed beside the one of the PC');
"""

DRAFT = HELPERS + r"""
const drafts = () => page.evaluate((pc) => new Promise((done) => {
  const open = indexedDB.open(`vpc-drafts-${pc}`);
  open.onsuccess = () => {
    const names = [...open.result.objectStoreNames], all = [];
    if (!names.length) return done('');
    const reading = open.result.transaction(names, 'readonly');
    for (const name of names) reading.objectStore(name).getAll().onsuccess = (event) => all.push(event.target.result);
    reading.oncomplete = () => { open.result.close(); done(JSON.stringify(all)); };
  };
}), job.pc);
await begin('a.txt');
await write('// draft\n');
await page.waitForTimeout(3500);
if (!(await drafts()).includes('// draft')) throw new Error('no draft is kept of an ordinary file');
await page.reload(); await unlock(); await openFile('a.txt');
await holds('// draft');
await shot('the unsaved text is back after the page was loaded anew');
await openFile('.env');
await write('SECRET_LINE=1\n');
await page.getByText(/No draft/).first().waitFor();
await shot('of a file with a secret no draft is kept, and the page says so');
await page.waitForTimeout(3500);
if ((await drafts()).includes('SECRET_LINE')) throw new Error('the text of .env is kept in the browser');
await page.reload(); await unlock(); await openFile('.env');
if (await page.locator('.cm-content:visible', { hasText: 'SECRET_LINE' }).count()) throw new Error('the text of .env came back');
"""

BESIDE = HELPERS + r"""
await begin('a.txt');
if (!finger) {
  await side('Files');
  await entry('new.txt').click({ button: 'right' });
  await press(page.getByText('Open beside'));
  await page.locator('.cm-content').nth(1).waitFor();
  await shot('two files side by side');
  await press(page.getByRole('button', { name: /, Ctrl `$/ }));
} else await press(page.getByRole('tab', { name: 'Terminal', exact: true }));
await page.locator('.xterm-screen:visible').first().waitFor(); await page.waitForTimeout(1500);
if (finger) { await page.locator('textarea[aria-label^="Command for"]').fill('pwd'); await press(button('Send')); }
else { await page.locator('.xterm-screen:visible').first().click(); await page.keyboard.type('pwd\n'); }
await ask('terminal', `\\n${root}`);
await shot('the terminal of the same project beside the text');
if (finger) { await page.evaluate(() => document.activeElement.blur()); await press(page.getByRole('tab', { name: 'Code', exact: true })); await holds('the needle here'); }   // the keyboard covers the switch
"""


async def _kept(world, size, args, got):
    keep(world, f"{size}-files.json", {"cat": await mine(world, f"cd {shlex.quote(args['root'])} && cat a.txt sub/b.ts")})


async def _git_do(world):
    """With git, then once without it (a breaks case: git is taken away and put back)."""
    found = {}
    for size in SIZES:
        args, asks = await project(world, size)
        found[size] = await browse(world, size, GIT, args, asks)
        keep(world, f"{size}-git.txt", await mine(world, f"git -C {shlex.quote(args['root'])} status --porcelain=v2 --branch"))
    args, asks = await project(world, "bare")
    await sh(world.m, GIT_AWAY)
    for size in SIZES:
        found[f"{size} without git"] = await browse(world, size, WITHOUT_GIT, args, asks)
    return found


async def _git_undo(world):
    await sh(world.m, GIT_BACK)


CASES = {f"page.code.{name}": row(body, project, _kept) for name, body in (
    ("open", OPEN), ("write", WRITE), ("find", FIND), ("tabs", TABS), ("tree", TREE), ("search", SEARCH), ("diff", DIFF),
    ("changed", CHANGED), ("draft", DRAFT), ("beside", BESIDE))}
CASES["page.code.git"] = Case(_git_do, row(GIT).proof, undo=_git_undo, breaks=True)
