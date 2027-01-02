// What no press can do with files on their way: the answer of a PUT, leaving the page, the line that comes back, the screen that was let go,
// and a store for shared files that does not open.
const T = 'src/areas/files/transfers';
const cors = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': 'x-offset, content-type', 'Access-Control-Allow-Methods': 'GET, PUT' };
const FILE = { name: 'by hand.bin', mimeType: 'application/octet-stream', buffer: Buffer.alloc(300_000, 1) };
/** Sends one file from the sheet that the scene `send` has open. `answered`: what the PC says to the bytes; without it they are never taken. */
const send = async (page, answered) => {
  await page.route('**/up/**', answered ? (route) => route.fulfill({ headers: cors, json: answered }) : () => new Promise(() => {}));
  await page.getByLabel('Files to send').setInputFiles([FILE]);
  await page.waitForTimeout(800);
};
const whole = { saved: '/home/mercy/by hand.bin', offset: FILE.buffer.length, checked: true };
// A function of its own for each line: one that serves three would carry only the scene that it was given last.
const on = (scene, step) => Object.assign((page) => step(page), { scene });
const tell = (page, make) => page.evaluate(make);

/** A file into the field of a line that asks to choose it again. The bytes are never taken. */
const chooseAgain = async (page) => {
  await page.route('**/up/**', () => new Promise(() => {}));
  // The scene `transfers-gone` made every file unreadable: the one that he chooses now is a new one.
  await page.evaluate(() => { if (window.__read) Blob.prototype.arrayBuffer = window.__read; });
  await page.locator('input[aria-label$=" again"]').first().setInputFiles([FILE]);
  await page.waitForTimeout(500);
};
/** The same for a line whose file is gone: it is another one, and goes under its own name. "Cancel" is pressed in the scene `transfers-other`. */
const sendAnother = async (page) => {
  await chooseAgain(page);
  await page.getByRole('dialog').getByRole('button', { name: 'Send it' }).click();
  await page.waitForTimeout(500);
};

export const steps = {
  // No route in front of the PUT: only a body that really leaves has progress to tell.
  [`${T}/queue/put.ts#put/request.upload.onprogress[0]`]: on('send', async (page) => { await page.getByLabel('Files to send').setInputFiles([FILE]); await page.waitForTimeout(800); }),
  [`${T}/SendSheet.tsx#field/input.onChange[0]`]: on('send', async (page) => send(page)),
  [`${T}/Earlier.tsx#ChooseAgain/input.onChange[0]`]: on('transfers-again', chooseAgain),
  [`${T}/ItemLine.tsx#ItemLine/input.onChange[0]`]: on('transfers-gone', chooseAgain),
  [`${T}/ItemLine.tsx#ItemLine/AnotherFile.onClose[0]`]: on('transfers-gone', sendAnother),
  [`${T}/LostLines.tsx#LostLine/input.onChange[0]`]: on('transfers-lost', chooseAgain),
  [`${T}/queue/put.ts#put/request.onload[0]`]: on('send', async (page) => send(page, whole)),
  [`${T}/queue/put.ts#put/request.onloadend[0]`]: on('send', async (page) => send(page, whole)),
  [`${T}/queue/lost.ts#top/window.on:pagehide[0]`]: on('send', async (page) => { await send(page); await tell(page, () => window.dispatchEvent(new PageTransitionEvent('pagehide'))); }),
  [`${T}/lib/leaving.ts#top/window.on:beforeunload[0]`]: on('send', async (page) => { await send(page); await tell(page, () => window.dispatchEvent(new Event('beforeunload', { cancelable: true }))); }),
  [`${T}/queue/pause.ts#top/window.on:online[0]`]: on('send', async (page) => { await send(page); await tell(page, () => window.dispatchEvent(new Event('online'))); }),
  [`${T}/lib/device.ts#stayAwake/held.on:release[0]`]: on('send', async (page) => {
    await page.evaluate(() => Object.defineProperty(navigator, 'wakeLock', { configurable: true, value: { request: async () => ({ addEventListener: (name, let_go) => { window.__letGo = let_go; }, release: async () => {} }) } }));
    await send(page);
    await page.waitForFunction(() => window.__letGo);
    await tell(page, () => window.__letGo());
  }),
  // A store of a later build does not open for this one: the page shows that there is nothing to send.
  [`${T}/inbox/db.ts#change/open.onerror[0]`]: on('share-none', async (page) => {
    await page.evaluate(() => new Promise((done) => { const later = indexedDB.open('vpc-share', 9); later.onsuccess = () => { later.result.close(); done(); }; later.onerror = done; }));
    await tell(page, () => window.dispatchEvent(new Event('focus')));
    await page.waitForTimeout(500);
  }),
};
