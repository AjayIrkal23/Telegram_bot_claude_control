// The fixtures of the PCs of a run (contracts 2), made from the data that the pictures of the areas use: the caps that
// make one a girni, the topics of network, devices, desktop and packages, and an answer for every action of the agent
// that would touch this PC. Figures, processes, services and logs are the real ones. A scenario changes a file with
// `world.fixture()`; without the file of an action the agent runs it for real.
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import * as desktop from '../src/areas/desktop/scene-data.mjs';
import * as devices from '../src/areas/devices/scene-data.mjs';
import * as network from '../src/areas/network/scene-data.mjs';
import * as system from '../src/areas/system/scene-data.mjs';
import { acts, CAPS } from '../src/core/testing/fixtures.ts';
import { readRegistry } from '../src/core/testing/registry.mjs';

/** Actions of the agent that change the desktop, its devices, a login or a service of this PC. */
export const TOUCHES = /^((display|windows|notify|guard|color|sys|bt|sound|media|print|cam|drive|power)\.|apps\.(launch|open|autostart|default|permission)$|clip\.set$|net\.proxy\.set$|svc\.user$|pm2\.op$|claude\.(open|stop|clear|stop_older|login|login_code)$|github\.login$)/;

const shared = {
  wifi: network.wifi, netuse: network.netuse, speed: { phase: 'idle', mbps: 0, bytes: 0 }, containers: system.containers, pm2: system.pm2, updates: system.updates,
  bt: devices.bt, sound: devices.sound, media: devices.media, printers: devices.printers, cameras: devices.cameras, drives: devices.drives,
  displays: desktop.displays, windows: desktop.windows, apps: desktop.apps, guard: desktop.guard,
};

/** `lab` is a second PC that is his alone. */
const PCS = {
  mercy: { caps: CAPS.mercy, topics: { ...shared, net: network.net, net_saved: network.saved } },
  girni: { caps: CAPS.girni, topics: { ...shared, net: network.girniNet, net_saved: network.girniSaved } },
  lab: { caps: CAPS.mercy, topics: { ...shared, net: network.net, net_saved: network.saved } },
};

function write(path: string, data: unknown) {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, JSON.stringify(data));
}

export function writeFixtures(folder: string) {
  const touching = (readRegistry().actions.mercy as { id: string; level: string; by: string }[])
    .filter(({ id, level, by }) => by === 'A' && level !== 'L' && TOUCHES.test(id));
  for (const [name, { caps, topics }] of Object.entries(PCS)) {
    write(join(folder, name, 'caps.json'), caps);
    for (const [topic, data] of Object.entries(topics)) write(join(folder, name, 'topics', `${topic}.json`), data);
    for (const { id } of touching) write(join(folder, name, 'acts', `${id}.json`), acts[id] ?? null);
  }
}
