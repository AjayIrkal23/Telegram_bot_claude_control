// A check of pwa-check.mjs: the launch pictures, chosen by a real browser. Apple takes a picture only when its line matches the screen to
// the point, so each screen is emulated as an iPhone or iPad reports it: device-width and device-height stay those of the upright screen.
import assert from 'node:assert/strict';
import { launchPictures, SCREENS } from './launch.mjs';

export const launchCheck = {
  async 'every screen of an iPhone and iPad gets exactly one launch picture, in its size'({ page, context }) {
    const cdp = await context.newCDPSession(page);
    const screens = SCREENS.flatMap(([width, height, scale, pad]) => (pad ? [false, true] : [false]).flatMap((lying) =>
      ['light', 'dark'].map((theme) => ({ width, height, scale, lying, theme }))));
    assert.equal(screens.length, launchPictures().length);
    for (const { width, height, scale, lying, theme } of screens) {
      const view = lying ? { width: height, height: width } : { width, height };
      await page.emulateMedia({ colorScheme: theme });
      await cdp.send('Emulation.setDeviceMetricsOverride', { ...view, screenWidth: width, screenHeight: height, deviceScaleFactor: scale, mobile: true });
      const found = await page.evaluate(async () => Promise.all(
        [...document.querySelectorAll('link[rel="apple-touch-startup-image"]')].filter(({ media }) => matchMedia(media).matches).map(async ({ href }) => {
          const picture = new Image();
          picture.src = href;
          await picture.decode();
          return `${new URL(href).pathname} ${picture.naturalWidth}x${picture.naturalHeight}`;
        })));
      const size = `${view.width * scale}x${view.height * scale}`;
      assert.deepEqual(found, [`/icons/launch/${size}-${theme}.png ${size}`], `${width}x${height}@${scale} ${lying ? 'lying ' : ''}${theme}`);
    }
    await cdp.send('Emulation.clearDeviceMetricsOverride');
    await page.emulateMedia({ colorScheme: null });
  },
};
