// Which browser the scripts start: Google Chrome when the PC has it, else the newest full Chromium in Playwright's folder.
import { existsSync, readdirSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const kept = join(homedir(), '.cache/ms-playwright');
const programs = () => (existsSync(kept) ? readdirSync(kept) : [])
  .filter((name) => /^chromium-\d+$/.test(name))
  .sort((a, b) => Number(b.slice(9)) - Number(a.slice(9)))
  .map((name) => join(kept, name, 'chrome-linux64/chrome'))
  .filter((path) => existsSync(path));

export const chrome = existsSync('/opt/google/chrome/chrome') || !programs().length ? { channel: 'chrome' } : { executablePath: programs()[0] };
