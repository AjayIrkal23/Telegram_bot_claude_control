"""The rows of the terminal in the page (ui-terminal-files.md 1), worked with finger and mouse (browser.py): the shell and
the tmux of this Ubuntu say what arrived."""
import base64
from pathlib import Path

from vpc.tests.data.transfer.onmachine import python
from vpc.tests.machines.case import keep, sh
from vpc.tests.machines.cases.browser import row, seen, terminals
from vpc.tests.machines.machine import USER

RECORDED = Path(__file__).resolve().parents[2] / "data/term_files"
# A program that asks the terminal what it is, what colour it has and where its cursor stands. The page answers nothing.
QUESTIONS = "\x1b[c\x1b[>c\x1b[6n\x1b]10;?\x07\x1b]11;?\x07\x1b[?u\x1bP$qm\x1b\\"

# What the bodies share: the terminal in front, and typing into it as that size does.
HELPERS = r"""
const screens = page.locator('.xterm-screen:visible');
const settle = async () => { await screens.first().waitFor(); await page.waitForTimeout(1200); };
const show = async (title) => {
  if (finger) await press(page.getByText(title, { exact: true }).first());
  else await press(page.getByRole('tab', { name: new RegExp(`^${title}`) }));
  await settle();
};
const run = async (title, command) => {
  if (finger) { await page.getByLabel(`Command for ${title}`).fill(command); await press(button('Send')); }
  else { await screens.first().click(); await page.keyboard.type(`${command}\n`); }
};
// A button of the top bar. With the keyboard open the bar moves and the tap is lost: noted as a fault, then tapped again.
const top = async (name, there) => {
  await press(button(name));
  await page.waitForTimeout(800);
  if (await there()) return;
  fit.push(`with the keyboard open, the first tap on "${name}" of a terminal only closes the keyboard`);
  await press(button(name));
};
const back = () => top('Back', () => page.evaluate(() => history.state.path.length === 2));
const more = () => top('More', () => page.getByRole('dialog').first().isVisible());
"""

TABS = HELPERS + r"""
await open([job.pc, 'terminal']);
await show('one'); await run('one', 'echo first-$((6*7))'); await ask('said', 'one', 'first-42');
await shot('the first terminal');
if (finger) await back();
await show('two'); await run('two', 'echo second-$((8*8))'); await ask('said', 'two', 'second-64');
await shot('the second one');
if (finger) await back();
await press(button('New terminal').first());
await press(page.getByRole('button', { name: /^Open( in .*)?$/ }));
await ask('count', 3);
await settle();
await shot('a third one, opened from the page');
"""

SPLIT = HELPERS + r"""
await open([job.pc, 'terminal']);
if (finger) {
  await show('one');
  if (await button('Split').count()) throw new Error('a phone is offered a split');
  await shot('a phone shows one terminal at a time');
  return;
}
await show('one');
await press(button('Split'));
await screens.nth(1).waitFor(); await page.waitForTimeout(1200);
await screens.nth(1).click(); await page.keyboard.type('echo right-$((1+1))\n'); await ask('said', 'two', 'right-2');
await screens.nth(0).click(); await page.keyboard.type('echo left-$((2+2))\n'); await ask('said', 'one', 'left-4');
const [before] = await ask('size', 'two');
const box = await page.getByRole('separator', { name: 'Size of the two terminals' }).boundingBox();
const y = box.y + box.height / 2;
await page.mouse.move(box.x + box.width / 2, y); await page.mouse.down();
await page.mouse.move(box.x - 300, y, { steps: 8 }); await page.mouse.up();
await ask('wider', 'two', before);
await shot('two side by side, the edge moved');
await press(button('One above the other'));
await page.waitForTimeout(1200);
await shot('one above the other');
await page.reload(); await unlock(); await go([job.pc, 'terminal']);
await screens.nth(1).waitFor();
await button('Side by side').waitFor();
await shot('the split is back after the page was loaded anew');
await press(button('Split'));                        // this browser keeps the split, and the rows after want one terminal
"""

FIND = HELPERS + r"""
await open([job.pc, 'terminal', job.args.ids.one]);
await settle();
await press(button('History'));
await page.getByRole('log').waitFor();
await page.getByLabel('Find in one').fill('needle-7');
await page.locator('mark[data-now]').waitFor();
const mark = await page.locator('mark[data-now]').innerText();
if (mark !== 'needle-7') throw new Error(`the mark says ${mark}`);
await shot('the place found, 300 lines above the end');
await press(button('Back to the terminal'));
await settle();
"""

PROMPTS = HELPERS + r"""
await open([job.pc, 'terminal', job.args.ids.one]);
await settle();
await press(button('History'));
const log = page.getByRole('log');
await log.waitFor(); await page.waitForTimeout(1000);
const at = () => log.evaluate((element) => element.scrollTop);
const step = async (name) => { await press(button(name)); await page.waitForTimeout(600); return at(); };
const end = await at();
const one = await step('Command before');
const two = await step('Command before');
if (!(two < one && one <= end)) throw new Error(`Command before did not go back: ${end} ${one} ${two}`);
await shot('at the prompt of a command before');
const three = await step('Command after');
if (!(three > two)) fit.push(`Command after does not go on from the prompt before: it stands at ${two} and then ${three}`);
"""

KEYS = HELPERS + r"""
await open([job.pc, 'terminal', job.args.ids.one]);
await settle();
if (finger) { await press(button('Type key by key')); await page.waitForTimeout(400); } else await screens.first().click();
const type = (words) => page.keyboard.type(words, { delay: 25 });
const key = (name, real) => (finger ? press(button(name)) : page.keyboard.press(real));
const control = async (letter) => {
  if (finger) { await press(button('Control for the next key')); await type(letter); } else await page.keyboard.press(`Control+${letter}`);
};
await type('ech'); await key('Tab', 'Tab'); await type('tabbed-$((1+2))\n'); await ask('said', 'one', 'tabbed-3');
await type('cat\n'); await type('inside\n'); await ask('said', 'one', 'inside\\s+inside'); await control('d');
await type('echo again-$((9*9))\n'); await ask('said', 'one', 'again-81');
await key('Up', 'ArrowUp'); await type('\n'); await ask('said', 'one', 'again-81[\\s\\S]*again-81');
await type('sleep 100\n'); await control('c'); await type('echo free-$((5+5))\n'); await ask('said', 'one', 'free-10');
await shot('Tab, the end of input, the arrow and Control C reached the shell');
const mark = sent.length;
await type('cat ~/questions; echo asked-$((2+3))\n'); await ask('said', 'one', 'asked-5');
await page.waitForTimeout(2000);
const answered = sent.slice(mark).filter((frame) => frame.to === '/ws/term' && frame.bytes && frame.text.includes('\x1b'));
if (answered.length) throw new Error(`the page answered a question of a program: ${JSON.stringify(answered[0].text)}`);
"""

COMMANDS = HELPERS + r"""
await open([job.pc, 'terminal', job.args.ids.one]);
await settle();
const sheet = async () => {
  if (finger) { await more(); await press(button('Commands').last()); } else await press(button('Commands').first());
};
await sheet();
await press(button('Save one'));
await page.getByLabel('Command', { exact: true }).fill(`echo saved-${job.size}-$((5*5))`);
await page.getByLabel('Name', { exact: true }).fill(`five ${job.size}`);
await press(button('Save'));
const saved = page.getByText(`five ${job.size}`, { exact: true });
await saved.waitFor();
await shot('a command saved for this folder');
await press(saved); await press(saved);
await ask('said', 'one', `saved-${job.size}-25`);
await page.reload(); await unlock(); await go([job.pc, 'terminal', job.args.ids.one]);
await settle(); await sheet();
await saved.waitFor();
await shot('it is still there after the page was loaded anew');
"""

PATHS = HELPERS + r"""
await open([job.pc, 'terminal', job.args.ids.one]);
await settle();
await ask('say', 'one', 'clear; echo /etc/hosts');
await page.waitForTimeout(1500);
const [cols, lines] = await ask('size', 'one');
const box = await screens.first().boundingBox();
const position = { x: (box.width / cols) * 3, y: box.height / lines / 2 };
if (finger) await screens.first().tap({ position }); else await screens.first().click({ position });
await button('Open in the editor').waitFor();
await shot('the whole path, before anything opens');
await press(button('Open in the editor'));
await page.locator('.cm-content', { hasText: 'localhost' }).first().waitFor();
await shot('the file of that path in the editor');
"""

CLAUDE = HELPERS + r"""
await open([job.pc, 'terminal', job.args.ids.one]);
await settle();
await ask('say', 'one', `clear; cat ~/claude-${job.size}; sleep 600`);
await page.waitForTimeout(2500);
await shot('the recorded screen of Claude Code');
await ask('said', 'one', 'Claude');
if (finger) { await press(button('Type key by key')); await page.waitForTimeout(400); } else await screens.first().click();
if (finger) { await press(button('Control for the next key')); await page.keyboard.type('c'); } else await page.keyboard.press('Control+c');
await ask('say', 'one', "clear; printf '\\033[?2004h'; cat -v");
await page.waitForTimeout(800);
for (const [name, real] of [['Escape', 'Escape'], ['Shift and Tab', 'Shift+Tab'], ['Up', 'ArrowUp']]) {
  if (finger) await press(button(name)); else await page.keyboard.press(real);
}
await page.keyboard.press('Enter');
await ask('said', 'one', '\\^\\[\\^\\[\\[Z\\^\\[\\[A|\\^\\[\\^\\[\\[Z\\^\\[OA');
await more();
await press(button('Paste').last());
await page.getByLabel('Text to paste').fill('line one\nline two');
await press(button('Paste 2 lines'));
await ask('said', 'one', '\\^\\[\\[200~line one');
await page.keyboard.press('Enter');
await ask('said', 'one', 'line two\\^\\[\\[201~');
await shot('its keys, and two lines pasted as one');
"""


def _plain(*titles):
    async def before(world, size):
        return await terminals(world, *titles)
    return before


async def _find_before(world, size):
    args, asks = await terminals(world, "one")
    await asks["say"]("one", "clear; for i in $(seq 1 300); do echo line-$i; done; echo needle-$((3+4)); seq 301 600")
    await asks["said"]("one", r"\n600 *\n")             # capture-pane -J keeps the spaces at a line's end
    return args, asks


async def _prompts_before(world, size):
    args, asks = await terminals(world, "one")
    for number in (1, 2, 3):
        await asks["say"]("one", f"seq 1 150; echo ran-{number}")
        await asks["said"]("one", rf"\nran-{number} *\n")
    return args, asks


async def _keys_before(world, size):
    args, asks = await terminals(world, "one")
    await python(world, "import os, sys\nopen(os.path.expanduser('~/questions'), 'w').write(sys.argv[1])", QUESTIONS)
    return args, asks


async def _claude_before(world, size):
    args, asks = await terminals(world, "one")
    recorded = (RECORDED / ("claude_code_phone.bin" if size == "phone" else "claude_code.bin")).read_bytes()
    await sh(world.m, f"echo {base64.b64encode(recorded).decode()} | base64 -d > ~/claude-{size}", USER)
    return args, asks


async def _screen_kept(world, size, args, got):
    keep(world, f"{size}-screens.json", {title: await seen(world, ident) for title, ident in args["ids"].items()})


CASES = {
    "page.term.tabs": row(TABS, _plain("one", "two"), _screen_kept),
    "page.term.split": row(SPLIT, _plain("one", "two"), _screen_kept),
    "page.term.find": row(FIND, _find_before),
    "page.term.prompts": row(PROMPTS, _prompts_before),
    "page.term.keys": row(KEYS, _keys_before, _screen_kept),
    "page.term.commands": row(COMMANDS, _plain("one"), _screen_kept),
    "page.term.paths": row(PATHS, _plain("one")),
    "page.term.claude": row(CLAUDE, _claude_before, _screen_kept),
}
