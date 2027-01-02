// What no press reaches: the listeners of the terminal's picture and of the app round it. Each step does what a finger, a clipboard or
// the browser does; the tool keeps the two pictures of it.
const AREA = 'src/areas/terminal';

/** Fingers that the browser itself plays, so that xterm makes its own gestures of them. */
async function fingers(page, ...moves) {
  const touch = await page.context().newCDPSession(page);
  for (const [type, ...points] of moves) await touch.send('Input.dispatchTouchEvent', { type, touchPoints: points.map(([x, y], id) => ({ x, y, id })) });
  await touch.detach();
}

const picture = async (page) => (await page.locator('.xterm-screen').first().boundingBox());

/** `scene`: where the step is taken. */
const at = (scene, step) => Object.assign(step, { scene });

/** The browser says by itself that the window or the network changed. */
const says = (target, name) => at('shell', async (page, { settle }) => {
  await page.evaluate(([to, type]) => (to === 'window' ? window : document).dispatchEvent(new Event(type)), [target, name]);
  await settle();
});

/** The phone's window gets lower, as when the keyboard comes. */
const lower = at('shell', async (page, { settle }) => {
  const size = page.viewportSize();
  await page.setViewportSize({ width: size.width, height: Math.round(size.height * 0.6) });
  await settle();
});

/** A key that the app keeps for itself while one of the terminals on the computer has the keyboard. */
const ownKey = (scene, nth) => at(scene, async (page, { settle }) => {
  await page.locator('.xterm-screen').nth(nth).click();
  await page.keyboard.press('Control+Shift+ArrowRight');
  await settle();
});

/** A paste of the phone's keyboard goes into the hidden field, which no finger reaches. A computer has no such field. */
const pasted = at('claude-phone', async (page, { settle }) => {
  await page.getByRole('textbox', { name: /^Keyboard of/ }).evaluate((field) => {
    const data = new DataTransfer();
    data.setData('text/plain', 'cd ~/CODE_FILES\nls');
    field.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }));
  });
  await settle();
});

/** Enter in a field sends its form, which a press on a button does not do. */
const entered = (scene, label, text) => at(scene, async (page, { settle }) => {
  const field = page.getByRole('dialog').getByLabel(label);
  if (text) await field.fill(text);
  await field.press('Enter');
  await settle();
});

/** A terminal that is not in front prints something: its tab says so. */
const printed = at('desk-list', async (page, { settle }) => {
  const sockets = [];
  await page.routeWebSocket(/\/ws\/term$/, (socket) => {
    sockets.push(socket);
    socket.onMessage((message) => {
      if (typeof message === 'string' && JSON.parse(message).ticket) socket.send(JSON.stringify({ t: 'ok', id: 't', title: 'tests', root: false }));
    });
  });
  await page.getByRole('tab', { name: /^tests/ }).click();
  await settle();
  await page.getByRole('tab', { name: /^build/ }).click();
  await settle();
  sockets[0].send(Buffer.from('12 passed\r\n'));
  await settle();
});

export const steps = {
  [`${AREA}/desk/Desk.tsx#Desk/TerminalPane.onOwnKey[0]`]: ownKey('desk-list', 0),
  [`${AREA}/desk/Desk.tsx#Desk/TerminalPane.onOwnKey[1]`]: ownKey('desk-split', 1),
  [`${AREA}/desk/Desk.tsx#Desk/TerminalPane.onPrinted[0]`]: printed,
  [`${AREA}/desk/Edge.tsx#Edge/div.onDoubleClick[0]`]: at('desk-split', async (page, { settle }) => {
    await page.getByRole('separator', { name: 'Size of the two terminals' }).dblclick();
    await settle();
  }),
  [`${AREA}/history/History.tsx#History/form.onSubmit[0]`]: at('history-find', async (page, { settle }) => {
    await page.getByLabel('Find in build').press('Enter');
    await settle();
  }),
  [`${AREA}/input/KeysField.tsx#KeysField/textarea.onPaste[0]`]: pasted,
  [`${AREA}/pane.tsx#Pane/KeysField.onPaste[0]`]: pasted,
  [`${AREA}/list/NewSheet.tsx#NewSheet/form.onSubmit[0]`]: entered('new', 'Folder'),
  [`${AREA}/parts/MoreSheet.tsx#MoreSheet/TextRow.onSave[0]`]: entered('more', 'Name', 'release build'),
  [`${AREA}/emulator/emulator.ts#createEmulator/host.on:paste[0]`]: at('shell', async (page, { settle }) => {
    await page.evaluate(() => {
      const data = new DataTransfer();
      data.setData('text/plain', 'cd ~/CODE_FILES\nls');
      document.querySelector('.xterm-helper-textarea').dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }));
    });
    await settle();
  }),
  [`${AREA}/emulator/touch.ts#bindTouch/host.on:touchmove[0]`]: at('shell', async (page, { settle }) => {
    const { x, y } = await picture(page);
    await fingers(page, ['touchStart', [x + 100, y + 100]], ['touchMove', [x + 100, y + 160]], ['touchMove', [x + 100, y + 220]], ['touchEnd']);
    await settle();
  }),
  // A swipe down that no program wants opens the history.
  [`${AREA}/emulator/touch.ts#bindTouch/host.on:GESTURE[0]`]: at('shell', async (page, { settle }) => {
    const { x, y } = await picture(page);
    await fingers(page, ['touchStart', [x + 100, y + 60]], ...[90, 130, 170, 210, 250].map((down) => ['touchMove', [x + 100, y + down]]), ['touchEnd']);
    await settle();
  }),
  [`${AREA}/emulator/touch.ts#bindTouch/host.on:touchcancel[0]`]: at('shell', async (page, { settle }) => {
    const { x, y } = await picture(page);
    await fingers(page, ['touchStart', [x + 100, y + 100]], ['touchCancel']);
    await settle();
  }),
  [`${AREA}/emulator/touch.ts#bindTouch/host.on:contextmenu[0]`]: at('shell', async (page, { settle }) => {
    await page.locator('.xterm-screen').first().dispatchEvent('contextmenu');
    await settle();
  }),
  [`${AREA}/hooks/useStage.ts#useStage/document.on:visibilitychange[0]`]: says('document', 'visibilitychange'),
  [`${AREA}/hooks/useStage.ts#useStage/window.on:online[0]`]: says('window', 'online'),
  [`${AREA}/hooks/useRoom.ts#useRoom/target.on:resize[0]`]: lower,
  [`${AREA}/input/LineField.tsx#LineField/window.on:resize[0]`]: lower,
};
