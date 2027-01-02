// What no scene shows of the live screen: the app hidden and back, a phone turned, the line of the phone changing, two fingers
// on the picture, a finger on the small map and on the edge, and a window that loses the focus.
const step = (scene, run) => Object.assign(run, { scene });

const seen = (page, state) => page.evaluate((to) => {
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => to });
  document.dispatchEvent(new Event('visibilitychange'));
}, state);
const left = (page, type) => page.evaluate((name) => window.dispatchEvent(new PageTransitionEvent(name, { persisted: true })), type);

/** Fingers as a phone says them: each step holds the places of all fingers, `end` is how they leave. */
async function fingers(page, path, end = 'touchEnd') {
  const cdp = await page.context().newCDPSession(page);
  const say = (type, touchPoints) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: touchPoints.map((one, id) => ({ ...one, id })) });
  await say('touchStart', path[0]);
  for (const places of path.slice(1)) {
    await page.waitForTimeout(40);
    await say('touchMove', places);
  }
  await say(end, []);
  await cdp.detach();
}

const middle = async (locator) => {
  const box = await locator.boundingBox();
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
};

export const steps = {
  'src/areas/screen/away.ts#onAway/document.on:visibilitychange[0]': step('live', async (page, { settle }) => {
    await seen(page, 'hidden');
    await settle();
    await seen(page, 'visible');
    await settle();
  }),
  'src/areas/screen/away.ts#onAway/window.on:pagehide[0]': step('live', async (page, { settle }) => {
    await left(page, 'pagehide');
    await settle();
    await left(page, 'pageshow');
    await settle();
  }),
  'src/areas/screen/away.ts#onAway/window.on:pageshow[0]': step('live', async (page, { settle }) => {
    await left(page, 'pagehide');
    await left(page, 'pageshow');
    await settle();
  }),
  'src/areas/screen/hooks/useShape.ts#useShape/window.on:resize[0]': step('live', async (page, { settle }) => {
    const { width, height } = page.viewportSize();
    await page.setViewportSize({ width: height, height: width });
    await settle();
  }),
  'src/areas/screen/hooks/useShape.ts#useShape/view.on:resize[0]': step('live', async (page, { settle }) => {
    const { width, height } = page.viewportSize();
    await page.setViewportSize({ width, height: height - 80 });
    await settle();
  }),
  'src/areas/screen/picture/network.ts#onNetwork/now.on:change[0]': step('live', async (page, { settle }) => {
    await page.evaluate(() => navigator.connection.dispatchEvent(new Event('change')));
    await settle();
  }),
  'src/areas/screen/stage.ts#top/window.on:blur[0]': step('live', async (page, { settle }) => {
    await page.evaluate(() => window.dispatchEvent(new Event('blur')));
    await settle();
  }),
  // Two fingers on the picture, apart: it comes closer.
  'src/areas/screen/input/hands.ts#top/handlers.onPicture[0]': step('live', async (page, { settle }) => {
    const { x, y } = await middle(page.getByRole('img', { name: /, live$/ }));
    await fingers(page, [0, 20, 40, 60].map((far) => [{ x: x - 30 - far, y }, { x: x + 30 + far, y }]));
    await settle();
  }),
  // A finger on the small map takes the view there.
  'src/areas/screen/picture/minimap.ts#top/map.on:name[0]': step('zoomed', async (page, { settle }) => {
    const { x, y } = await middle(page.getByRole('img', { name: 'The whole monitor and the part on view' }));
    await fingers(page, [[{ x, y }], [{ x: x + 20, y: y + 8 }], [{ x: x + 30, y: y + 12 }]]);
    await settle();
  }),
  // The phone takes the finger away in the middle of pulling the edge (a call, a gesture of the system). A scene of the phone alone: a
  // computer has no mouse area.
  'src/areas/screen/split/Edge.tsx#Edge/div.onPointerCancel[0]': step('area-large', async (page, { settle }) => {
    const { x, y } = await middle(page.getByRole('separator', { name: 'Size of the mouse area' }));
    await fingers(page, [[{ x, y }], [{ x, y: y + 40 }], [{ x, y: y + 80 }]], 'touchCancel');
    await settle();
  }),
};
