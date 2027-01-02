// What the stand-in of the desktop's pictures says has to be what a PC says: each PC names itself, and one without GNOME serves the pages
// that the agent names (`handshake.py`).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { scenes } from '../src/areas/desktop/scenes.mjs';
import { readRegistry } from '../src/core/testing/registry.mjs';
import { states } from './states/desktop.mjs';

const from = (name) => scenes.find((one) => one.name === name);

test('a page of girni names girni, not the other PC', () => {
  const { acts } = from('sharing').set.pcs.girni;
  const value = (panel, id) => acts['settings.list']({ panel }).find((row) => row.id === id).value;
  assert.equal(value('mouse', 'touchpad'), 'girni has no touchpad.');
  assert.equal(value('sharing', 'name'), 'girni');
});

test('a PC without a desktop serves every page but those of the desktop', () => {
  const { pages, desktop } = readRegistry();
  assert.deepEqual(states(from)['dock:no-desktop'].set.pcs.mercy.pages, pages.filter((page) => !desktop.includes(page)));
});
