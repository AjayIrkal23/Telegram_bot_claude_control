// The web login: what a browser sees that only has the address (contracts 25, ui-shell 4). Behind those of the core in scripts/scenes.mjs.
import { button } from '../../../scripts/hands.mjs';

const WEB = { user: 'ajay', password: 'correct horse battery staple' };
const visitor = { mercy: { paired: false, web: WEB }, girni: { paired: false } };
const byCode = { pcs: { mercy: { unlocked: false, web: WEB } }, path: ['mercy', 'settings', 'paired'] };

async function signIn(page, user, password) {
  await page.locator('input[name=username]').fill(user);
  await page.locator('input[name=password]').fill(password);
  await button(page, 'Sign in').click();
}

export const scenes = [
  { name: 'login', set: { pcs: visitor }, do: async ({ page }) => { await button(page, 'Sign in').waitFor(); } },
  { name: 'login-wrong', set: { pcs: visitor }, do: async ({ page }) => { await signIn(page, 'ajay', 'not his password at all'); await page.getByRole('alert').waitFor(); } },
  { name: 'login-looks', set: { pcs: visitor }, do: async ({ page }) => { await signIn(page, WEB.user, WEB.password); await page.getByText('CPU').first().waitFor(); } },
  { name: 'login-busy', set: { pcs: { ...visitor, mercy: { paired: false, web: { ...WEB, busy: true } } } }, do: async ({ page }) => { await signIn(page, WEB.user, WEB.password); await page.getByRole('alert').waitFor(); } },
  // A browser that came by a code, at the PC of the web login: its unlock sheet offers the password too (25.2).
  { name: 'login-unlock', set: byCode, do: async ({ page }) => { await button(page, 'Sign in with name and password').waitFor(); } },
  { name: 'login-sheet', set: byCode, do: async ({ page }) => { await button(page, 'Sign in with name and password').click(); await page.locator('input[name=password]').waitFor(); } },
  {
    // "Your PCs" needs the unlock: a browser that only looks is asked at once to be confirmed (25.4).
    name: 'login-first-control', set: { pcs: visitor },
    do: async ({ page }) => { await signIn(page, WEB.user, WEB.password); await button(page, 'Your PCs').click(); await page.getByText('First time on this browser.', { exact: false }).waitFor(); },
  },
  {
    // Thrown out: a new password, "Not me" or time end what a sign-in may see.
    name: 'login-thrown-out', set: { pcs: visitor },
    do: async ({ page, pcs }) => { await signIn(page, WEB.user, WEB.password); await page.getByText('CPU').first().waitFor(); pcs.mercy.endLooking(); await page.locator('input[name=password]').waitFor(); },
  },
];
