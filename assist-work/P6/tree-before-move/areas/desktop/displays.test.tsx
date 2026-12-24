import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { change, draftOf, mirror, moveBeside, moveTo, settle, sizeOf } from './displayModel.ts';
import { DisplaysPage } from './DisplaysPage.tsx';
import { answers, DISPLAYS, monitor } from './fixtures.ts';

const monitors = DISPLAYS.monitors;
const items = () => draftOf(monitors);
const at = (list: ReturnType<typeof items>, connector: string) => list.find((i) => i.connector === connector)!;
const overlaps = (list: ReturnType<typeof items>) => {
  const boxes = list.filter((i) => i.enabled && !i.mirror_of).map((i) => ({ ...i, ...sizeOf(i, monitors, 1) }));
  return boxes.some((a, n) => boxes.slice(n + 1).some((b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h));
};

describe('the arrangement', () => {
  it('counts the size in logical pixels on a desk that does, turned when upright', () => {
    const one = { ...items()[0], scale: 1.5, transform: 1 };
    expect(sizeOf(one, monitors, 1)).toEqual({ w: 720, h: 1280 });
    expect(sizeOf(one, monitors, 2)).toEqual({ w: 1080, h: 1920 });
  });

  it('snaps a dropped monitor to the edge of the others, without overlap, from 0, 0', () => {
    const moved = moveTo(items(), 'HDMI-2', 1900, 1100, monitors, 1);
    expect(overlaps(moved)).toBe(false);
    expect(Math.min(...moved.map((i) => i.x))).toBe(0);
    expect(Math.min(...moved.map((i) => i.y))).toBe(0);
    expect(at(moved, 'HDMI-2').y).toBe(1080);
  });

  it('places beside another without dragging', () => {
    const left = moveBeside(items(), 'HDMI-2', 'left', 'HDMI-3', monitors, 1);
    expect([at(left, 'HDMI-2').x, at(left, 'HDMI-3').x, at(left, 'DP-4').x]).toEqual([0, 1920, 3840]);
  });

  it('keeps one main monitor, and lets the others close the gap when one goes off', () => {
    const main = change(items(), 'HDMI-3', { primary: true }, monitors, 1);
    expect(main.filter((i) => i.primary).map((i) => i.connector)).toEqual(['HDMI-3']);
    const off = change(items(), 'DP-4', { enabled: false }, monitors, 1);
    expect(off.filter((i) => i.primary).map((i) => i.connector)).toEqual(['HDMI-3']);
    expect(at(off, 'HDMI-2').x).toBe(1920);
    expect(overlaps(off)).toBe(false);
  });

  it('keeps them apart after a smaller resolution', () => {
    const small = change(items(), 'DP-4', { mode: '1280x720@60.000', scale: 1 }, monitors, 1);
    expect(overlaps(small)).toBe(false);
    expect(at(small, 'HDMI-2').x).toBe(3200);
  });

  it('mirrors with the same resolution and drops the mirror when its source goes off', () => {
    const mirrored = mirror(items(), 'HDMI-2', 'DP-4', monitors, 1);
    expect(at(mirrored, 'HDMI-2')).toMatchObject({ mirror_of: 'DP-4', x: at(mirrored, 'DP-4').x, primary: false });
    const gone = change(mirrored, 'DP-4', { enabled: false }, monitors, 1);
    expect(at(gone, 'HDMI-2').mirror_of).toBeUndefined();
  });

  it('leaves a PC without any monitor on as it is', () => {
    expect(settle(items().map((i) => ({ ...i, enabled: false })), monitors, 1).every((i) => !i.enabled)).toBe(true);
    expect(monitor('X', 'x', 0).enabled).toBe(true);
  });
});

const show = (options: Parameters<typeof renderArea>[1] = {}) =>
  renderArea(<DisplaysPage />, { act: answers(), topics: { displays: DISPLAYS }, ...options });
const click = (element: HTMLElement) => act(async () => { fireEvent.click(element); });
const applied = (link: { ran: { id: string; args: any }[] }) => link.ran.filter((r) => r.id === 'display.apply');
/** The sheet of a choice closes on its own; then the one of the monitor is closed. */
const closeMonitor = async () => {
  await waitFor(() => expect(screen.getAllByRole('button', { name: 'Close' })).toHaveLength(1));
  await click(screen.getByRole('button', { name: 'Close' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
};

describe('the page Displays', () => {
  it('draws every monitor and applies what he changed, after asking', async () => {
    const view = show();
    const apply = await screen.findByRole('button', { name: 'Apply' });
    expect((apply as HTMLButtonElement).disabled).toBe(true);
    await click(screen.getByRole('button', { name: /^LG$/ }).closest('button')!);
    await click(screen.getByRole('button', { name: /^Orientation/ }));
    await click(screen.getByRole('radio', { name: 'Portrait left' }));
    await closeMonitor();
    await click(apply);
    await click(await screen.findByRole('button', { name: 'Yes' }));
    await waitFor(() => expect(applied(view.link)).toHaveLength(1));
    const layout = JSON.parse(applied(view.link)[0].args.layout);
    expect(layout).toHaveLength(3);
    expect(layout.find((i: any) => i.connector === 'HDMI-2')).toMatchObject({ transform: 1, enabled: true });
    expect(Object.keys(layout[0]).sort()).toEqual(['connector', 'enabled', 'mode', 'primary', 'scale', 'transform', 'x', 'y']);
  });

  it('starts again from what the PC has when the PC changes', async () => {
    const view = show();
    await click((await screen.findAllByRole('button', { name: /LG/ }))[0]);
    await click(screen.getByRole('button', { name: /^Scale/ }));
    await click(screen.getByRole('radio', { name: '150 %' }));
    await closeMonitor();
    expect((screen.getByRole('button', { name: 'Apply' }) as HTMLButtonElement).disabled).toBe(false);
    await act(async () => view.link.tell('displays', { ...DISPLAYS, serial: 2, monitors: DISPLAYS.monitors.slice(0, 2) }));
    expect(screen.queryByRole('button', { name: /LG/ })).toBeNull();
    expect((screen.getByRole('button', { name: 'Apply' }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('says that there is no desktop when nobody is logged in', async () => {
    show({ topics: { displays: { serial: null, monitors: [], layout_mode: 1 } } });
    expect(await screen.findByText(/Nobody is logged in at mercy/)).toBeTruthy();
  });
});
