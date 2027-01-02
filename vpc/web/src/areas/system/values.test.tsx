import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import areas from './index.tsx';

const updates = (over: object = {}) => ({ apt: [], snap: [], firmware: [], reboot_required: [], auto: true, listed_at: 0, ...over });
const value = async (data: unknown) => {
  const Value = areas.find((area) => area.id === 'updates')!.Value!;
  const view = renderArea(<div data-testid="v"><Value /></div>, { topics: { updates: data } });
  const text = (await screen.findByTestId('v')).textContent;
  view.unmount();
  return text;
};

describe('what stands at the end of the row Updates', () => {
  it('says what waits, a restart first, and nothing while nothing is known', async () => {
    expect(await value(updates())).toBe('Up to date');
    expect(await value(updates({ snap: [{ name: 'a', version: '1' }] }))).toBe('1 update');
    expect(await value(updates({ apt: [{ security: true }, { security: false }], firmware: [{}] }))).toBe('3 updates');
    expect(await value(updates({ apt: [{ security: false }], reboot_required: ['libc6'] }))).toBe('Restart due');
    expect(await value(undefined)).toBe('');
  });

  it('the other rows of System say nothing: what they would say needs the unlock', () => {
    expect(areas.filter((area) => area.Value).map((area) => area.id)).toEqual(['updates']);
  });
});
