import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { DISPLAYS, GUARD, monitor } from './fixtures.ts';
import areas from './index.tsx';

const value = async (id: string, topics: Record<string, unknown>) => {
  const Value = areas.find((area) => area.id === id)!.Value!;
  const view = renderArea(<div data-testid="v"><Value /></div>, { topics });
  const text = (await screen.findByTestId('v')).textContent;
  view.unmount();
  return text;
};

describe('what stands at the end of a row of the settings', () => {
  it('Displays says the size of the one screen, or how many there are', async () => {
    expect(await value('displays', { displays: DISPLAYS })).toBe('3 monitors');
    const one = { ...DISPLAYS, monitors: [monitor('DP-4', 'Samsung', 0, true), monitor('HDMI-2', 'LG', 1920, false, { enabled: false })] };
    expect(await value('displays', { displays: one })).toBe('1920 × 1080');
    expect(await value('displays', { displays: { ...DISPLAYS, monitors: [] } })).toBe('');
  });

  it('Notifications says whether he is left alone, once that is known', async () => {
    expect(await value('notifications', { displays: { ...DISPLAYS, dnd: true } })).toBe('Do not disturb');
    expect(await value('notifications', { displays: DISPLAYS })).toBe('On');
    expect(await value('notifications', { displays: { ...DISPLAYS, dnd: undefined } })).toBe('');     // before the unlock
  });

  it('About names the system, Face Guard its state', async () => {
    expect(await value('about', { identity: { os: 'Ubuntu 22.04.5 LTS' } })).toBe('Ubuntu 22.04.5 LTS');
    expect(await value('guard', { guard: GUARD })).toBe('Locked');
    expect(await value('guard', {})).toBe('');
  });
});
