import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError, type AreaDef } from '../../core/index.ts';
import { currentPath } from '../../core/state/nav.ts';
import { askedText, holdToConfirm, renderApp, sayYes, type RenderAreaOptions } from '../../core/testing.tsx';
import { forgetPlaces } from './hooks/usePlaces.ts';
import area from './index.tsx';
import { diskOf, entry, HOME } from './testing/disk.ts';

beforeEach(() => { localStorage.clear(); forgetPlaces(); });
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const FOLDERS = { '/home/mercy': HOME, '/home/mercy/CODE_FILES': [entry('face_detect'), entry('todo.md')], '/home/mercy/Downloads': [], '/etc': [entry('ssh'), entry('hosts.conf', { owner: 'root' })] };
const job = (id: string, more = {}) => ({ id, title: 'Copy', kind: 'files.copy', state: 'running', progress: null, line: '', started: 1, root: false, ...more });
async function open(path: string[] = ['mercy', 'files'], more: Record<string, unknown> = {}, options: RenderAreaOptions = {}) {
  const disk = diskOf(FOLDERS, more);
  const view = renderApp(path, { areas: [area], act: disk.answer, ...options });
  await screen.findByRole('button', { name: 'More about this folder' }, { timeout: 5000 });
  await settle(async () => {});
  return { ...view, disk };
}
const sheet = () => within(screen.getAllByRole('dialog').at(-1)!);
const press = async (name: string) => settle(async () => { fireEvent.click(sheet().getByRole('button', { name })); });
/** Everything that can be done with these, as it opens for a mark or with the right button of a mouse. */
async function actionsOf(...names: string[]) {
  for (const name of names) fireEvent.click(await screen.findByRole('checkbox', { name: `Select ${name}` }));
  fireEvent.click(screen.getByRole('button', { name: 'More' }));
  await screen.findByRole('dialog');
}
const type = (label: string | RegExp, value: string) => fireEvent.change(sheet().getByLabelText(label), { target: { value } });

describe('names', () => {
  it('makes a folder, and says in the sheet when the name is taken or none', async () => {
    let taken = true;
    const { disk } = await open(undefined, { 'files.mkdir': () => { if (taken) throw new VpcError('refused', 'There is already something with that name.', { reason: 'exists' }); } });
    fireEvent.click(await screen.findByRole('button', { name: 'Add files or a folder' }));
    await press('New folder');
    type('Name', 'a/b');
    await press('Create');
    expect(sheet().getByRole('alert').textContent).toBe('mercy does not take that name.');
    expect(disk.of('files.mkdir')).toEqual([]);
    type('Name', 'photos');
    await press('Create');
    expect(sheet().getByRole('alert').textContent).toBe('There is already something with that name.');
    taken = false;
    const lists = disk.of('files.list').length;
    type('Name', 'new ;$(x)');
    await press('Create');
    expect(disk.of('files.mkdir').at(-1)).toEqual({ path: '/home/mercy/new ;$(x)' });
    await waitFor(() => expect(disk.of('files.list').length).toBe(lists + 1));
  });

  it('renames one, with the ending left out of the mark', async () => {
    const { disk } = await open();
    await actionsOf('report.pdf');
    await press('Rename');
    const field = sheet().getByLabelText<HTMLInputElement>('Name');
    expect([field.value, field.value.slice(field.selectionStart!, field.selectionEnd!)]).toEqual(['report.pdf', 'report']);
    type('Name', 'report 2025.pdf');
    await press('Rename');
    expect(disk.of('files.rename')).toEqual([{ path: '/home/mercy/report.pdf', name: 'report 2025.pdf' }]);
  });
});

describe('to another place', () => {
  it('moves by walking to the folder; the list is read again when the PC has finished', async () => {
    const { disk, link } = await open(undefined, { 'files.move': { job: 'j1' } });
    await actionsOf('report.pdf', 'photos');
    await press('Move');
    const go = () => sheet().getByRole<HTMLButtonElement>('button', { name: /^Move to / });
    await waitFor(() => expect(sheet().getByRole('button', { name: 'CODE_FILES, folder' })).toBeTruthy());
    expect(go().disabled).toBe(true);                                        // it lies here already
    expect(sheet().queryByText('report.pdf')).toBeNull();                    // files are no place to go to
    fireEvent.click(sheet().getByRole('button', { name: 'photos, folder' }));
    await settle(async () => {});
    expect(go().disabled).toBe(true);                                        // never into itself
    fireEvent.click(sheet().getByRole('button', { name: 'CODE_FILES' }));
    await waitFor(() => expect(go().textContent).toBe('Move to CODE_FILES'));
    await waitFor(() => expect(go().disabled).toBe(false));
    await press('Move to CODE_FILES');
    expect(disk.of('files.move')).toEqual([{ items: ['/home/mercy/report.pdf', '/home/mercy/photos'], dest: '/home/mercy/CODE_FILES', overwrite: false }]);
    const before = disk.of('files.list').length;
    await settle(async () => link.tell('jobs', { rows: [job('other', { state: 'done' }), job('j1')] }));
    expect(disk.of('files.list').length).toBe(before);
    await settle(async () => link.tell('jobs', { rows: [job('j1', { state: 'done' })] }));
    await waitFor(() => expect(disk.of('files.list').length).toBe(before + 1));
  });

  it('copies over something only when he has said so', async () => {
    const { disk } = await open(undefined, { 'files.copy': { job: 'j1' } });
    await actionsOf('report.pdf');
    await press('Copy');
    fireEvent.click(sheet().getByRole('button', { name: 'Downloads' }));
    fireEvent.click(sheet().getByRole('switch', { name: 'Replace what has the same name' }));
    await waitFor(() => expect(sheet().getByRole<HTMLButtonElement>('button', { name: 'Copy to Downloads' }).disabled).toBe(false));
    await press('Copy to Downloads');
    expect(disk.of('files.copy')).toEqual([{ items: ['/home/mercy/report.pdf'], dest: '/home/mercy/Downloads', overwrite: true }]);
  });

  it('looks at the folder again after each of two copies that run at once', async () => {
    let made = 0;
    const { disk, link } = await open(undefined, { 'files.copy': () => ({ job: `j${made += 1}` }) });
    for (const name of ['report.pdf', 'notes.txt']) {
      await actionsOf(name);
      await press('Copy');
      await press('Downloads');
      await press('Copy to Downloads');
      await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    }
    await settle(async () => link.tell('jobs', { rows: [job('j2'), job('j1')] }));
    const before = disk.of('files.list').length;
    await settle(async () => link.tell('jobs', { rows: [job('j2', { state: 'done' }), job('j1')] }));
    await waitFor(() => expect(disk.of('files.list').length).toBe(before + 1));
    await settle(async () => link.tell('jobs', { rows: [job('j2', { state: 'done' }), job('j1', { state: 'done' })] }));
    await waitFor(() => expect(disk.of('files.list').length).toBe(before + 2));
  });
});

describe('what cannot be undone', () => {
  it('wants the name of a folder typed and the button held', async () => {
    const { disk } = await open();
    await actionsOf('report.pdf', 'photos');
    await press('Delete for good');
    const remove = sheet().getByRole<HTMLButtonElement>('button', { name: 'Delete on mercy' });
    expect(remove.disabled).toBe(true);
    type('Type photos to confirm', 'photo');
    expect(remove.disabled).toBe(true);
    type('Type photos to confirm', 'photos');
    fireEvent.click(remove);
    expect(await askedText()).toBe('Delete 2 items on mercy for good?');
    expect(disk.of('files.delete')).toEqual([]);
    await holdToConfirm();
    await waitFor(() => expect(disk.of('files.delete')).toEqual([{ items: ['/home/mercy/report.pdf', '/home/mercy/photos'], typed: 'photos' }]));
  });

  it('puts a name that nobody can type into the field, and sends the bytes', async () => {
    const { disk } = await open();
    await actionsOf('caf\ufffd');
    await press('Delete for good');
    await press('Delete on mercy');
    await holdToConfirm();
    await waitFor(() => expect(disk.of('files.delete')).toEqual([{ items_b: ['L2hvbWUvbWVyY3kvY2Fm6Q'], typed: 'caf\ufffd' }]));
  });
});

describe('permissions and owner', () => {
  it('changes one right, or a number, and everything inside only with the name typed', async () => {
    const { disk } = await open();
    await actionsOf('photos');
    await press('Permissions');
    const run = await waitFor(() => sheet().getByRole('switch', { name: 'Others: Run' }));
    expect(run.getAttribute('aria-checked')).toBe('true');
    await settle(async () => { fireEvent.click(run); });
    expect(sheet().getByLabelText<HTMLInputElement>('As a number').value).toBe('0754');
    type('As a number', '98');
    expect(sheet().getByRole<HTMLButtonElement>('button', { name: 'Change' }).disabled).toBe(true);
    type('As a number', '0700');
    await settle(async () => { fireEvent.click(sheet().getByRole('switch', { name: 'Everything inside too' })); });
    expect(sheet().getByRole<HTMLButtonElement>('button', { name: 'Change' }).disabled).toBe(true);
    type('Type photos to confirm', 'photos');
    await press('Change');
    await sayYes();
    await waitFor(() => expect(disk.of('files.chmod')).toEqual([{ items: ['/home/mercy/photos'], mode: '0700', recursive: true, typed: 'photos' }]));
  });

  it('as root it is rfiles, with an owner and without a trash', async () => {
    const { disk, link } = await open(['mercy', 'files', 'root', '/etc']);
    await actionsOf('hosts.conf');
    expect(sheet().queryByRole('button', { name: 'Trash' })).toBeNull();
    await press('Owner');
    await waitFor(() => expect(sheet().getByLabelText<HTMLInputElement>('Owner').value).toBe('mercy'));
    type('Owner', 'root');
    type('Group', 'adm');
    await press('Change');
    await sayYes();
    await waitFor(() => expect(disk.of('rfiles.chown')).toEqual([{ items: ['/etc/hosts.conf'], owner: 'root', group: 'adm', recursive: false }]));
    expect(link.ran.filter(({ id }) => id.startsWith('rfiles.')).every(({ signed }) => signed)).toBe(true);
    expect(disk.asked.filter(({ id }) => id.startsWith('files.') && id !== 'files.places')).toEqual([]);
  });
});

describe('out of the PC', () => {
  it('downloads one as it is, straight from the PC, through a link', async () => {
    const clicked: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) { clicked.push(`${this.href} ${this.download}`); });
    const { disk } = await open(undefined, { 'files.download': { url: '/dl/T0K3N', name: 'report.pdf' } });
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Select report.pdf' }));
    await settle(async () => { fireEvent.click(screen.getByRole('button', { name: 'Download' })); });
    expect(disk.of('files.download')).toEqual([{ items: ['/home/mercy/report.pdf'] }]);
    expect(clicked).toEqual([expect.stringMatching(/^https:\/\/[^/]+\/dl\/T0K3N report\.pdf$/)]);
  });

  it('opens on the PC, prints, and shows every fact', async () => {
    const { disk } = await open(undefined, {}, { caps: { printing: true }, topics: { printers: { rows: [{ name: 'Office', state: 'idle', reason: 'none', default: false, jobs: [] }, { name: 'Home', state: 'idle', reason: 'none', default: true, jobs: [] }] } } });
    await actionsOf('report.pdf');
    await press('Open on mercy');
    expect(disk.of('apps.open')).toEqual([{ target: '/home/mercy/report.pdf' }]);
    await press('Print');
    expect(sheet().getAllByRole('button').map((one) => one.textContent).filter((text) => /Office|Home/.test(text ?? ''))).toEqual(['HomeReady', 'OfficeReady']);
    await settle(async () => { fireEvent.click(sheet().getByRole('button', { name: /^Home/ })); });
    expect(disk.of('print.file')).toEqual([{ printer: 'Home', path: '/home/mercy/report.pdf' }]);
    await actionsOf();
    await press('Properties');
    await waitFor(() => expect(sheet().getByText('/home/mercy/report.pdf')).toBeTruthy());
    expect(sheet().getByText('read and change')).toBeTruthy();
    expect(disk.of('files.stat').length).toBeGreaterThan(0);
  });

  it('gives no day of change where the PC knows none', async () => {
    await open(undefined, { 'files.stat': { type: 'file', path: '/home/mercy/report.pdf', mime: 'application/pdf', size: 1, mtime: 0, mode: '0644', owner: 'mercy', group: 'mercy', can_read: true, can_write: true } });
    await actionsOf('report.pdf');
    await press('Properties');
    await waitFor(() => expect(sheet().getByText('/home/mercy/report.pdf')).toBeTruthy());
    expect(sheet().queryByText('Changed')).toBeNull();
    expect(sheet().queryByText(/1970/)).toBeNull();
  });
});

it('offers the editor only when the app has one', async () => {
  const text = { 'files.read': { text: 'hello\n', size: 6, binary: false, sha256: 'x' } };
  const first = await open(undefined, text);
  await actionsOf('notes.txt');
  await waitFor(() => expect(sheet().getByRole('log')).toBeTruthy());
  expect(sheet().queryByRole('button', { name: 'Edit' })).toBeNull();
  first.unmount();
  const code: AreaDef = { ...area, id: 'code', Page: () => <p>editor</p> };
  await open(undefined, text, { areas: [area, code] });
  await actionsOf('notes.txt');
  fireEvent.click(await waitFor(() => sheet().getByRole('button', { name: 'Edit' })));
  expect(currentPath()).toEqual(['mercy', 'files', 'code', '/home/mercy/notes.txt']);
});

it('leaves out what this PC cannot do', async () => {
  const { link } = await open();
  expect(screen.getByRole('button', { name: 'Add files or a folder' })).toBeTruthy();
  await settle(async () => link.set({ actions: new Map([...link.get().actions].filter(([id]) => !['files.trash', 'files.chmod', 'apps.open', 'files.upload', 'files.mkdir', 'rfiles.list', 'files.trash_list'].includes(id))) }));
  expect(screen.queryByRole('button', { name: 'Add files or a folder' })).toBeNull();
  expect(screen.queryByRole('button', { name: '/ as root' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Trash' })).toBeNull();
  await actionsOf('report.pdf');
  for (const name of ['Trash', 'Permissions', 'Open on mercy']) expect(sheet().queryByRole('button', { name })).toBeNull();
  expect(sheet().getByRole('button', { name: 'Rename' })).toBeTruthy();
});
