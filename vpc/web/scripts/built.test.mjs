// Which areas a build for fit.mjs and look.mjs holds.   node --test scripts/built.test.mjs
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { toBuild } from './built.mjs';

test('the scenes of talk find the pages of other areas that they open, and no area is named twice', () => {
  assert.deepEqual(toBuild(['talk']), ['talk', 'overview', 'devices']);
  assert.deepEqual(toBuild(['talk', 'overview', 'devices']), ['talk', 'overview', 'devices']);
  assert.deepEqual(toBuild(['files']), ['files']);
  assert.deepEqual(toBuild([]), [], 'the core alone is built without any area, as before');
});
