import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { expect, test } from 'vitest';
import { Button } from '../kit/Button.tsx';
import { enterTelegram, leaveTelegram } from '../testing/fakeTelegram.ts';
import { holdToConfirm, renderArea, sayYes, typePin } from '../testing.tsx';
import { useAct } from './useAct.ts';

const Page = ({ id, args }: { id: string; args: object }) => {
  const run = useAct();
  return <Button onClick={() => run(id, args)}>Go</Button>;
};
const go = () => screen.getByRole('button', { name: 'Go' });
const turns = () => go().getAttribute('aria-busy') === 'true';
const press = () => act(async () => { fireEvent.click(go()); });

/** The page with one button; the PC answers to `id` when `answer` is called. */
function page(id: string, args: object) {
  let answer!: () => void;
  const waits = new Promise((done) => { answer = () => done(true); });
  renderArea(<Page id={id} args={args} />, { act: (ran) => (ran === id ? waits : { running: [], users: [] }) });
  return () => act(async () => { answer(); });
}

test('a button does not turn while its question waits for him, and turns while the PC works', async () => {
  const answer = page('power.profile', { name: 'performance' });
  await press();
  await waitFor(() => expect(turns()).toBe(true));       // this one asks nothing
  await answer();
  await waitFor(() => expect(turns()).toBe(false));
});

test('neither the question nor the PIN after it turns the button that led there; closed while the PC works, it does', async () => {
  const answer = page('power.reboot', { delay_min: 0 });
  await press();
  await screen.findByRole('button', { name: /^Hold/ });
  expect(turns()).toBe(false);
  await holdToConfirm();
  await screen.findByText('The PIN of mercy, for this one step');
  expect(turns()).toBe(false);
  await typePin();
  await act(async () => { fireEvent.click(screen.getAllByRole('button', { name: 'Close' }).at(-1)!); });
  expect(turns()).toBe(true);
  await answer();
  await waitFor(() => expect(turns()).toBe(false));
});

test('the button below the keys of the PIN says what it does, and to which PC', async () => {
  page('power.reboot', { delay_min: 0 });
  await press();
  await holdToConfirm();
  const pin = (await screen.findByText('The PIN of mercy, for this one step')).closest('dialog')!;
  expect(pin.querySelector('[data-kind="primary"]')!.textContent).toBe('Restart mercy');
});

test('after his yes the button turns until the PC has answered', async () => {
  const answer = page('job.cancel', { id: 'j' });
  await press();
  await waitFor(() => expect(document.querySelector('[data-answer]')).toBeTruthy());
  expect(turns()).toBe(false);
  await sayYes();
  expect(turns()).toBe(true);
  await answer();
  await waitFor(() => expect(turns()).toBe(false));
});

test('the same with the popup of Telegram', async () => {
  enterTelegram();
  try {
    let say!: (id: string) => void;
    window.Telegram!.WebApp!.showPopup = (_, done) => { say = done as typeof say; };
    const answer = page('job.cancel', { id: 'j' });
    await press();
    await waitFor(() => expect(say).toBeTruthy());
    expect(turns()).toBe(false);
    await act(async () => { say('yes'); });
    await waitFor(() => expect(turns()).toBe(true));
    await answer();
  } finally {
    leaveTelegram();
  }
});
