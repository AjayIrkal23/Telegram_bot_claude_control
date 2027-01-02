// What a press cannot reach in the editor: keys of the text, gestures, and events of the window or of the database.
const A = 'src/areas/code';
const TAB = 'application/x-assist-tab';          // what a dragged tab carries (frame/Tabs.tsx)
const on = (scene, work) => Object.assign((page, world) => work(page, world), { scene });
const editor = (page) => page.locator('.cm-content').first();
/** The cursor into a word of the file. */
const inWord = async (page) => { await page.locator('.cm-line', { hasText: 'holdPage' }).first().waitFor(); await page.getByText('holdPage').first().click(); };
const keys = (...chords) => async (page) => { await inWord(page); for (const chord of chords) await page.keyboard.press(chord); };
const event = (target, name) => (page) => page.evaluate(([which, what]) => (which === 'window' ? window : document).dispatchEvent(new Event(what)), [target, name]);
/** A tab of this app drawn over the right half of the text, taken away again, and let go there. */
const drag = (type) => async (page) => {
  await editor(page).waitFor();
  await editor(page).evaluate((node, [kind, mime]) => {
    const data = new DataTransfer();
    data.setData(mime, '/home/mercy/CODE_FILES/face_detect/src/guard.py');
    const box = node.getBoundingClientRect();
    const make = (name) => new DragEvent(name, { bubbles: true, cancelable: true, dataTransfer: data, clientX: box.right - 10, clientY: box.top + 40 });
    node.dispatchEvent(make('dragover'));
    if (kind !== 'dragover') node.dispatchEvent(make(kind));
  }, [type, TAB]);
};
/** Two fingers on the text, apart from each other. */
const fingers = (type) => async (page) => {
  await editor(page).waitFor();
  await editor(page).evaluate((node, kind) => {
    const box = node.getBoundingClientRect();
    const at = (id, x) => new Touch({ identifier: id, target: node, clientX: box.left + x, clientY: box.top + 60 });
    const send = (name, list) => node.dispatchEvent(new TouchEvent(name, { bubbles: true, cancelable: true, touches: list, targetTouches: list, changedTouches: list }));
    send('touchstart', [at(1, 60), at(2, 160)]);
    send('touchmove', [at(1, 40), at(2, 220)]);
    if (kind === 'touchcancel') send('touchcancel', []);
  }, type);
};

/** What only a computer has: on a phone the step does nothing. */
const atDesk = (scene, work) => on(scene, async (page, world) => { if (page.viewportSize().width >= 1000) await work(page, world); });
/** An edge that he draws, found by what it says. In a scene without a shell: a blinking cursor would hide what the drawing changes. */
const edge = (scene, name, work) => atDesk(scene, async (page) => {
  const bar = page.getByRole('separator', { name });
  await bar.waitFor();
  await work(page, bar);
});
const draw = async (page, bar) => {
  const box = await bar.boundingBox();
  const [x, y] = [box.x + box.width / 2, box.y + box.height / 2];
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + 60, y + 60, { steps: 4 });
  await page.mouse.up();
};
const files = (work) => edge('file', 'Width of the files', work);
const secondTab = async (page) => { const tab = page.locator('[role="tab"][title^="/"]').nth(1); await tab.waitFor(); return tab; };

export const steps = {
  [`${A}/frame/Edge.tsx#Edge/div.onPointerDown[0]`]: files(draw),
  [`${A}/frame/Edge.tsx#Edge/div.onPointerMove[0]`]: files(draw),
  [`${A}/frame/Edge.tsx#Edge/div.onPointerUp[0]`]: files(draw),
  [`${A}/frame/Edge.tsx#Edge/div.onPointerCancel[0]`]: files((page, bar) => bar.dispatchEvent('pointercancel', { pointerId: 1 })),
  [`${A}/frame/Edge.tsx#Edge/div.onDoubleClick[0]`]: files((page, bar) => bar.dblclick()),
  [`${A}/frame/Edge.tsx#Edge/div.onKeyDown[0]`]: files(async (page, bar) => { await bar.focus(); await page.keyboard.press('ArrowRight'); }),
  [`${A}/frame/Workbench.tsx#Workbench/Edge.onSize[0]`]: files(draw),
  [`${A}/frame/Workbench.tsx#Workbench/Edge.onSize[1]`]: edge('terminal-beside', /^Size of the /, draw),
  // Two files are open: a press on a tab of a longer row would open one file after the other.
  [`${A}/frame/Tabs.tsx#Tabs/button.onDragStart[0]`]: atDesk('two-files', async (page) => {
    await (await secondTab(page)).dispatchEvent('dragstart', { dataTransfer: await page.evaluateHandle(() => new DataTransfer()) });
  }),
  [`${A}/frame/Tabs.tsx#Tabs/button.onAuxClick[0]`]: atDesk('two-files', async (page) => { await (await secondTab(page)).click({ button: 'middle' }); }),
  // Who types on a phone and leaves the text: the signs below it go.
  [`${A}/frame/Held.tsx#Held/Editor.onTyping[0]`]: on('locked-typing', async (page) => {
    await editor(page).waitFor();
    await page.evaluate(() => document.activeElement?.blur());
    await editor(page).tap();
  }),
  [`${A}/project/FindFile.tsx#FindFile/SearchField.onSubmit[0]`]: on('find-file', async (page) => { await page.getByPlaceholder(/A part of the name/).press('Enter'); }),
  [`${A}/project/Tree.tsx#Tree/Lines.onKey[0]`]: on('tree', async (page) => {
    await page.getByRole('tree').focus();
    await page.keyboard.press('F2');
    await page.getByText('Move to the trash').waitFor();
  }),
  // A key that the app keeps while the shell has the keyboard: Control and the key above Tab leave the terminal.
  [`${A}/terminal/Beside.tsx#Beside/TerminalPane.onOwnKey[0]`]: on('terminal-beside', async (page) => {
    await page.locator('.xterm-helper-textarea').first().focus();
    await page.keyboard.press('Control+Backquote');
  }),
  // "Try again" stands there after 10 s without an answer. The kit puts its own function on that button, so the run cannot tell that the
  // caller's function is behind it: the step presses it. The grey block of a pane is that of a tab whose file is asked for only now.
  [`${A}/editor/Pane.tsx#Pane/Loading.onRetry[0]`]: atDesk('many-tabs', async (page, { pcs }) => {
    await editor(page).waitFor();
    pcs.mercy.options.acts['code.open'] = () => new Promise(() => {});
    await (await secondTab(page)).click();
    const retry = page.getByRole('button', { name: 'Try again' });
    await retry.waitFor({ timeout: 13_000 });
    await retry.click();
  }),
  [`${A}/editor/commands.ts#top/keymap.Tab[0]`]: on('file', keys('Tab')),
  [`${A}/editor/setup.ts#newState/keymap.Mod-d[0]`]: on('file', keys('Control+d', 'Control+d')),
  [`${A}/editor/setup.ts#newState/keymap.Mod-Shift-l[0]`]: on('file', keys('Control+Shift+l')),
  [`${A}/editor/pinch.ts#usePinch/element.on:touchmove[0]`]: on('file', fingers('touchmove')),
  [`${A}/editor/pinch.ts#usePinch/element.on:touchcancel[0]`]: on('file', fingers('touchcancel')),
  [`${A}/diff/draw.ts#follow/box.on:scroll[0]`]: on('difference', async (page) => {
    await editor(page).waitFor();
    await page.evaluate(() => document.querySelectorAll('[data-room] *').forEach((node) => { if (node.scrollHeight > node.clientHeight + 20) { node.scrollTop += 120; node.dispatchEvent(new Event('scroll')); } }));
  }),
  [`${A}/frame/useDropBeside.ts#useDropBeside/handlers.onDragOver[0]`]: on('many-tabs', drag('dragover')),
  [`${A}/frame/useDropBeside.ts#useDropBeside/handlers.onDragLeave[0]`]: on('many-tabs', drag('dragleave')),
  [`${A}/frame/useDropBeside.ts#useDropBeside/handlers.onDrop[0]`]: on('many-tabs', drag('drop')),
  [`${A}/project/useTree.ts#useTree/document.on:visibilitychange[0]`]: on('tree', event('document', 'visibilitychange')),
  [`${A}/work/drafting.ts#top/document.on:visibilitychange[0]`]: on('unsaved', event('document', 'visibilitychange')),
  [`${A}/work/drafting.ts#top/window.on:pagehide[0]`]: on('unsaved', event('window', 'pagehide')),
  // The core deletes the database of the drafts when the PC removes the device: the page lets it go.
  [`${A}/lib/drafts.ts#top/base.onversionchange[0]`]: on('unsaved', (page) => page.evaluate(() => new Promise((done) => {
    const ask = indexedDB.deleteDatabase('vpc-drafts-mercy');
    ask.onsuccess = ask.onerror = ask.onblocked = () => done();
  }))),
};
