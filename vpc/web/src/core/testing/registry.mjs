import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

// The real registry and the real list of PCs, read from `vpc/common` when the tests start: a text or a level that changes there
// changes here, and no copy can grow old.
const vpc = resolve(dirname(fileURLToPath(import.meta.url)), '../../../..');
const SCRIPT = `
import json, sys
sys.path.insert(0, ${JSON.stringify(dirname(vpc))})
from vpc.common import registry
pcs = json.load(open(${JSON.stringify(resolve(vpc, 'pcs.json'))}))
print(json.dumps({"topics": registry.TOPICS, "pages": registry.PAGES, "desktop": registry.DESKTOP_PAGES, "pcs": [{k: v for k, v in pc.items() if k != "wake"} for pc in pcs],
                  "actions": {pc["name"]: registry.for_pc(pc["name"], pc["shared"]) for pc in pcs}}))
`;

export function readRegistry() {
  const venv = resolve(vpc, '.venv/bin/python');
  return JSON.parse(execFileSync(existsSync(venv) ? venv : 'python3', ['-B', '-c', SCRIPT], { encoding: 'utf8', maxBuffer: 1 << 26 }));
}

export default function setup({ provide }) {
  provide('registry', readRegistry());
}
