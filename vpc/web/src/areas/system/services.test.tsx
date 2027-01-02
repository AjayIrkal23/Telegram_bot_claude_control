import { act, fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { askedText, holdToConfirm, renderArea, sayYes, typePin } from '../../core/testing.tsx';
import { currentPath } from '../../core/state/nav.ts';
import { operations } from './ServiceSheet.tsx';
import { ServicesPage } from './ServicesPage.tsx';
import type { ServiceRow } from './types.ts';

const service = (over: Partial<ServiceRow>): ServiceRow => ({ unit: 'cron.service', desc: 'Regular jobs', active: 'active', sub: 'running', enabled: 'enabled', mem: 1, ...over });
const nm = service({
  unit: 'NetworkManager.service', desc: 'Network Manager',
  protect: { stop: ['refuse', 'Without it nobody can reach mercy from here.'], disable: ['refuse', 'Without it nobody can reach mercy from here.'],
    mask: ['refuse', 'Without it nobody can reach mercy from here.'], restart: ['danger', 'The connection drops for a few seconds.'] },
});
const show = (topics: Record<string, unknown>, pc = 'mercy', caps: Record<string, boolean> = {}) => renderArea(<ServicesPage />, { pc, caps, topics });
const open = async (name: string) => fireEvent.click(await screen.findByRole('button', { name: new RegExp(`^${name}`) }));
const press = (name: string) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });
const ran = (view: ReturnType<typeof show>) => view.link.ran.filter((r) => r.id !== 'power.impact');

describe('the services', () => {
  it('shows state and whether each starts with the PC', async () => {
    show({ services: { rows: [service({}), service({ unit: 'apport.service', active: 'failed', sub: 'failed' })], failed: 1 } });
    expect(await screen.findByText('running')).toBeTruthy();
    expect(screen.getByText('failed')).toBeTruthy();
    expect(screen.getAllByText('enabled')).toHaveLength(2);
  });

  it('NetworkManager has Restart and no Stop, and says why', async () => {
    show({ services: { rows: [nm], failed: 0 } });
    await open('NetworkManager');
    expect(await screen.findByText('Without it nobody can reach mercy from here.')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Stop' }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole('button', { name: 'Restart' }) as HTMLButtonElement).disabled).toBe(false);
    expect((screen.getByRole('button', { name: 'Disable' }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('a protected restart opens the hold sheet and runs svc.protected', async () => {
    const view = show({ services: { rows: [nm], failed: 0 } });
    await open('NetworkManager');
    await press('Restart');
    expect(await askedText()).toBe('Restart NetworkManager.service on mercy? The connection drops for a few seconds.');
    await holdToConfirm();
    await typePin();
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'svc.protected', args: { unit: 'NetworkManager.service', op: 'restart' } }));
  });

  it('stops an ordinary system service with svc.system after asking', async () => {
    const view = show({ services: { rows: [service({})], failed: 0 } });
    await open('cron');
    await press('Stop');
    expect(await screen.findByText('Stop cron.service on mercy?')).toBeTruthy();
    await sayYes();
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'svc.system', signed: true }));
  });

  it('uses svc.user for his own services, where a protected one is refused', async () => {
    const view = show({ services: { rows: [service({ unit: 'gnome-terminal-server.service', protect: { stop: ['refuse', 'End it under Processes.'] } }), service({ unit: 'pipewire.service' })], failed: 0 } });
    fireEvent.click(await screen.findByRole('button', { name: 'Filter' }));
    fireEvent.click(await screen.findByRole('tab', { name: 'User' }));
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    await open('gnome-terminal-server');
    expect((screen.getByRole('button', { name: 'Stop' }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByRole('button', { name: 'Mask' })).toBeNull();
    fireEvent.click(screen.getAllByRole('button', { name: 'Close' })[0]);
    await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    await open('pipewire');
    await press('Restart');
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'svc.user', args: { unit: 'pipewire.service', op: 'restart' } }));
  });

  it('opens the journal of a service', async () => {
    show({ services: { rows: [service({})], failed: 0 } });
    await open('cron');
    await press('Logs');
    expect(currentPath()).toEqual(['mercy', 'settings', 'logs', 'cron.service']);
  });

  it('offers only what makes sense for the state', () => {
    expect(operations(service({}), 'system')).toEqual(['stop', 'restart', 'disable', 'mask']);
    expect(operations(service({ active: 'inactive', enabled: 'disabled' }), 'system')).toEqual(['start', 'enable', 'mask']);
    expect(operations(service({ enabled: 'static' }), 'system')).toEqual(['stop', 'restart', 'mask']);
    expect(operations(service({ active: 'inactive', enabled: 'masked' }), 'system')).toEqual(['unmask']);
    expect(operations(service({ enabled: 'enabled' }), 'user')).toEqual(['stop', 'restart', 'disable']);
  });
});

describe('the timers', () => {
  it('say when they run and offer Run now, which starts their service', async () => {
    const view = show({ timers: { rows: [{ timer: 'fstrim.timer', unit: 'fstrim.service', active: 'active', enabled: 'enabled', next: null, last: null }] } });
    fireEvent.click(await screen.findByRole('tab', { name: 'Timers' }));
    expect(await screen.findByText('next not planned, last never')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /fstrim/ }));
    await press('Run now');
    await sayYes();
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'svc.system', args: { unit: 'fstrim.service', op: 'start' } }));
  });
});

describe('pm2', () => {
  const rows = [{ id: 0, name: 'ppl-backend', status: 'online', restarts: 4, cpu: 3, mem: 100 * 1024 ** 2 }];

  it('has a tab only where it runs', async () => {
    show({ services: { rows: [], failed: 0 } });
    expect(await screen.findByRole('tab', { name: 'Services' })).toBeTruthy();
    expect(screen.queryByRole('tab', { name: 'pm2' })).toBeNull();
  });

  it('on a PC that others use a restart is held and needs the PIN', async () => {
    const view = show({ pm2: { rows } }, 'girni', { pm2: true });
    fireEvent.click(await screen.findByRole('tab', { name: 'pm2' }));
    expect(await screen.findByText('After a restart of the PC pm2 starts what it had saved.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /ppl-backend/ }));
    await press('Restart');
    expect(await askedText()).toBe('Restart ppl-backend on girni? Colleagues work on girni. It stands still for a moment and runs again.');
    await holdToConfirm();
    await typePin();
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'pm2.op', args: { id: 0, name: 'ppl-backend', op: 'restart' } }));
  });
});
