import { expect, test } from 'vitest';
import browserPage from '../../index.html?raw';
import telegramPage from '../../tg/index.html?raw';
import offline from '../../public/offline.html?raw';
import worker from '../../public/sw.js?raw';
import { APP_NAME, APP_SHORT } from './name.ts';

test('the files that cannot import the name carry the same one', () => {
  for (const page of [browserPage, telegramPage, offline]) expect(page).toContain(`<title>${APP_NAME}</title>`);
  expect(browserPage).toContain(`apple-mobile-web-app-title" content="${APP_SHORT}"`);
  expect(worker).toContain(`'${APP_NAME}'`);
});
