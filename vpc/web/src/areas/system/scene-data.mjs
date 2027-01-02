// Data for the pictures of the System pages: long names, many rows, protected things.
const MB = 1024 ** 2;
const GB = 1024 ** 3;

export const why = 'The licence app and the data uploader in terminal windows stop, and nothing starts them again.';

export const procs = {
  total: 1189,
  rows: Array.from({ length: 60 }, (_, i) => ({
    pid: 1000 + i, ppid: i % 3 ? 1000 + i - 1 : 1, start: 500 + i,
    name: i === 0 ? 'DOCKET-Flask_Application-5001' : `worker-${i}-with-a-longer-name`, user: i % 4 ? 'docketrun' : 'root', cpu: 190 - i * 3,
    rss: (i === 0 ? 13.4 : 0.1) * GB, nice: 0, own: i % 4 !== 0, unit: i % 2 ? 'ollama.service' : '',
    cmd: '/usr/bin/python3 -I /opt/a/very/long/folder/of/the/application/server.py --port 5001 --password *** --config=/etc/docketrun/config.yaml',
    ...(i === 0 ? { protect: ['danger', why] } : {}), ...(i === 1 ? { service: { unit: 'ollama.service', user: false } } : {}),
    ...(i === 2 ? { container: { id: 'a'.repeat(64), name: 'cvat_server' } } : {}),
  })),
};

/** A program that nothing ends, not even by way of its service; it runs with a lowered priority. */
export const refused = {
  ...procs.rows[1], name: 'NetworkManager', user: 'root', own: false, nice: 10, ppid: 1, unit: 'NetworkManager.service', cmd: '/usr/sbin/NetworkManager --no-daemon',
  protect: ['refuse', 'Without it nobody can reach girni from here.'], service: { unit: 'NetworkManager.service', user: false },
};

/** The reasons name the PC that gives them, as `common/protect.py` does. */
export const servicesOf = (pc) => ({
  failed: 1,
  rows: [
    { unit: 'apport-autoreport.service', desc: 'Process error reports when automatic reporting is enabled', active: 'failed', sub: 'failed', enabled: 'static', mem: null },
    { unit: 'NetworkManager.service', desc: 'Network Manager', active: 'active', sub: 'running', enabled: 'enabled', mem: 7 * MB,
      protect: { ...Object.fromEntries(['stop', 'disable', 'mask'].map((op) => [op, ['refuse', `Without it nobody can reach ${pc} from here.`]])), restart: ['danger', 'The connection drops for a few seconds.'] } },
    { unit: 'docketrun-license-management-service-with-a-long-name.service', desc: 'A service of the office that does something long and important', active: 'active', sub: 'exited', enabled: 'enabled', mem: 1 * GB },
    ...Array.from({ length: 80 }, (_, i) => ({ unit: `service-${i}.service`, desc: `Service number ${i}`, active: i % 3 ? 'inactive' : 'active', sub: 'dead', enabled: 'disabled', mem: null })),
  ],
});

export const timers = {
  rows: [
    { timer: 'sysstat-collect.timer', unit: 'sysstat-collect.service', active: 'active', enabled: 'enabled', next: 1_797_999_000, last: 1_797_998_401 },
    { timer: 'a-timer-with-a-very-long-name-that-goes-on-and-on.timer', unit: 'a.service', active: 'inactive', enabled: 'disabled', next: null, last: null },
  ],
};

export const pm2 = {
  rows: [
    { id: 0, name: 'ppl-backend', status: 'online', restarts: 4, cpu: 3, mem: 312 * MB },
    { id: 1, name: 'cpvconverter-with-a-very-long-name-for-the-converter', status: 'stopped', restarts: 440128, cpu: 0, mem: 0 },
  ],
};

export const containers = {
  rows: [
    { id: 'a'.repeat(64), name: 'cvat_server', image: 'cvat/server:v2.14.1-with-a-long-tag', state: 'running', status: 'Up 2 days (healthy)', project: 'cvat', cpu: 112.5, mem: 4 * GB, ports: ['0.0.0.0:8080->8080/tcp', '[::]:8080->8080/tcp', '9090/tcp'], protect: ['danger', 'CVAT stops; its containers are removed.'] },
    { id: 'b'.repeat(64), name: 'udpclone_postgres_of_the_old_setup', image: 'postgres:16', state: 'exited', status: 'Exited (0) 3 days ago', project: '', cpu: null, mem: null, ports: [] },
  ],
};

const line = 'This is a very long line of the journal, with a path /usr/docketrun/log/really/deep/inside/the/folders that does not end where the phone ends and goes on';
export const journal = {
  rows: Array.from({ length: 40 }, (_, i) => ({ t: 1_790_000_000 + i, prio: i % 7 ? 6 : 3, unit: i === 37 ? 'a-service-with-a-very-long-name-indeed-and-more@dev-disk.service' : i % 2 ? 'warp-svc.service' : 'kernel', msg: i % 3 ? `line ${i}` : line })),
  skipped: 300, cursor: 's=1',
};
export const logs = {
  rows: Array.from({ length: 30 }, (_, i) => ({ t: 1_790_000_000 + i, stream: i % 5 ? 'out' : 'err', line: i % 3 ? `output ${i}` : line })),
  skipped: 0,
};

export const sessions = { rows: [{ id: '2', user: 'docketrun', type: 'x11', state: 'active', remote: false, locked: false, idle_s: 190 }, { id: '9', user: 'a-colleague-with-a-long-name', type: 'tty', state: 'active', remote: true, locked: true, idle_s: null }] };

export const updates = {
  apt: Array.from({ length: 40 }, (_, i) => ({ name: i === 0 ? 'linux-image-6.8.0-163-generic' : i === 1 ? 'libnvidia-compute-550' : `package-with-a-rather-long-name-${i}`, from: '2.39-0ubuntu8.3', to: '2.39-0ubuntu8.4+with-a-long-suffix', security: i < 3 })),
  snap: [{ name: 'firefox', version: '162.0.2-1' }, { name: 'gnome-46-2404', version: '0+git.b31ceab-sdk0+git.0b74af0' }],
  firmware: [{ device: '362301da643102b9f38477387e2193e57abaa590', name: 'UEFI revocation database of the board', from: '20230501', to: '20260707' }],
  reboot_required: ['dbus', 'libc6', 'network-manager', 'systemd', 'linux-image', 'udev', 'libssl3', 'openssh-server'], auto: true, listed_at: 1_797_996_429,
};
export const simulation = { install: ['linux-image-6.8.0-163-generic', 'linux-modules-6.8.0-163-generic'], upgrade: ['libnvidia-compute-550', 'mariadb-server', 'postgresql-16', ...Array.from({ length: 40 }, (_, i) => `lib-${i}`)], remove: ['old-nvidia-driver-535', 'something-else'] };
/** What keeps the PC on the network goes neither by itself nor with another program: then there is no button (agent/system/packages.py). */
export const simulate = ({ op, names = [] }) => {
  if (op !== 'remove') return simulation;
  const found = { install: [], upgrade: [], remove: [...names, `${names[0]}-gnome`] };
  return names.includes('network-manager') ? { ...found, refused: 'This app and the way to mercy need network-manager.' } : found;
};
export const users = { rows: [{ name: 'docketrun', uid: 1000, full: 'Docketrun', admin: true, shell: '/bin/bash', me: true }, { name: 'a-very-long-account-name-of-32-ch', uid: 1001, full: 'A person with a long full name that goes on', admin: false, shell: '/bin/bash', me: false }] };
export const jobs = { rows: [{ id: 'j1', title: 'Upgrade all packages of this computer', kind: 'pkg.apt.upgrade', state: 'running', progress: 0.43, line: 'Unpacking libgnome-desktop-4-2:amd64 (44.5-1ubuntu2.3) over (44.4-1ubuntu1) ...', started: 1_790_000_000, root: true }] };
