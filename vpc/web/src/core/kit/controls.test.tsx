import { act, fireEvent, render, screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { renderArea } from '../testing.tsx';
import { HoldButton } from './Button.tsx';
import { Choice, TextRow } from './Fields.tsx';
import { Row } from './Rows.tsx';
import { Sheet } from './Sheet.tsx';
import { SliderRow } from './Slider.tsx';
import { Loading } from './States.tsx';

const never = () => new Promise<never>(() => {});

test('a value is sent once while the PC works on it', () => {
  const save = vi.fn(never);
  render(<TextRow label="Name" value="a" onSave={save} />);
  const field = screen.getByLabelText('Name');
  fireEvent.change(field, { target: { value: 'b' } });
  fireEvent.submit(field.closest('form')!);
  fireEvent.submit(field.closest('form')!);
  expect(save).toHaveBeenCalledTimes(1);
});

test('a choice that the PC still works on is not opened again', async () => {
  vi.useFakeTimers();
  const change = vi.fn(never);
  render(<Choice label="Sleep" value="never" options={[{ v: 'never', label: 'Never' }, { v: 'soon', label: 'Soon' }]} onChange={change} />);
  fireEvent.click(screen.getByRole('button'));
  fireEvent.click(screen.getByRole('radio', { name: 'Soon' }));
  await act(async () => { vi.advanceTimersByTime(500); });
  fireEvent.click(screen.getByRole('button'));
  expect(screen.queryByRole('radiogroup')).toBeNull();
});

test('a drag that the browser takes away for scrolling sends nothing', () => {
  const change = vi.fn();
  render(<SliderRow label="Volume" value={40} min={0} max={100} onChange={change} />);
  const slider = screen.getByRole<HTMLInputElement>('slider');
  fireEvent.pointerDown(slider);
  fireEvent.change(slider, { target: { value: '70' } });
  fireEvent.pointerCancel(slider);
  fireEvent.blur(slider);
  expect(change).not.toHaveBeenCalled();
  expect(slider.value).toBe('40');
});

test('what he let go of is sent once, also when the slider loses the focus while the PC works', () => {
  const change = vi.fn(never);
  render(<SliderRow label="Volume" value={40} min={0} max={100} onChange={change} />);
  const slider = screen.getByRole('slider');
  fireEvent.change(slider, { target: { value: '70' } });
  fireEvent.keyUp(slider, { key: 'ArrowRight' });
  fireEvent.blur(slider);
  expect(change).toHaveBeenCalledTimes(1);
});

test('with `live`, the value that went while he moved is not said again when he lets go', async () => {
  const change = vi.fn();
  render(<SliderRow label="Volume" value={40} min={0} max={100} live onChange={change} />);
  const slider = screen.getByRole<HTMLInputElement>('slider');
  fireEvent.change(slider, { target: { value: '41' } });
  await act(async () => { fireEvent.keyUp(slider, { key: 'ArrowRight' }); });
  expect(change.mock.calls).toEqual([[41]]);
  expect(slider.value).toBe('40');                         // the draft is dropped: what the PC says stands
});

test('a row shows that it works', () => {
  render(<Row title="One zip" onClick={never} />);
  const row = screen.getByRole('button');
  expect(row.querySelector('[aria-hidden="true"]')).toBeNull();
  fireEvent.click(row);
  expect(row.querySelector('[aria-hidden="true"]')).not.toBeNull();
});

// A browser gives the focus back to what opened a dialog only when the dialog is closed while it is in the page.
test('a sheet is closed before it is taken out of the page', () => {
  const inPage: boolean[] = [];
  vi.spyOn(HTMLDialogElement.prototype, 'close').mockImplementation(function close(this: HTMLDialogElement) { inPage.push(this.isConnected); });
  renderArea(<Sheet open onClose={() => {}} title="Remove">x</Sheet>).unmount();
  expect(inPage).toEqual([true]);
  vi.restoreAllMocks();
});

test('a finger that comes down on a sheet and lets go beside it does not close it, one that taps beside it does', () => {
  const close = vi.fn();
  renderArea(<Sheet open onClose={close} title="Remove"><p>x</p></Sheet>);
  const dialog = document.querySelector('dialog')!;
  fireEvent.pointerDown(screen.getByText('x'));
  fireEvent.click(dialog);                                           // where both are, says the browser
  expect(close).not.toHaveBeenCalled();
  fireEvent.pointerDown(dialog);
  expect(close).not.toHaveBeenCalled();                              // else the click that follows meets what lies behind
  fireEvent.click(dialog);
  expect(close).toHaveBeenCalledTimes(1);
});

test('the second tap of a double tap does not press what the sheet has put under the finger, one elsewhere or later does', async () => {
  const [close, run] = [vi.fn(), vi.fn()];
  const sheet = (open: boolean) => <Sheet open={open} onClose={close} title="Keys"><button type="button" onClick={run}>Print screen</button></Sheet>;
  const { rerender } = renderArea(sheet(false));
  const at = (x: number, y: number) => ({ clientX: x, clientY: y });
  const tap = (on: Element, place: object) => { fireEvent.pointerDown(on, place); fireEvent.click(on, place); };
  tap(document.body, at(200, 700));
  rerender(sheet(true));
  tap(screen.getByText('Print screen'), at(204, 703));
  tap(document.querySelector('dialog')!, at(196, 698));
  expect(run).not.toHaveBeenCalled();
  expect(close).not.toHaveBeenCalled();
  tap(screen.getByText('Print screen'), at(200, 600));
  expect(run).toHaveBeenCalledTimes(1);
  await act(() => new Promise((done) => { setTimeout(done, 450); }));
  tap(screen.getByText('Print screen'), at(204, 703));
  expect(run).toHaveBeenCalledTimes(2);
});

test('a key answers a sheet at once, also when he pressed near the corner of the window before', () => {
  const run = vi.fn();
  fireEvent.pointerDown(document.body, { clientX: 5, clientY: 5 });
  renderArea(<Sheet open onClose={() => {}} title="Keys"><button type="button" onClick={run}>Print screen</button></Sheet>);
  fireEvent.click(screen.getByText('Print screen'));                 // Enter comes as a click at 0, 0
  expect(run).toHaveBeenCalledTimes(1);
});

test('two fingers that only tap a button that has to be held do nothing', () => {
  vi.useFakeTimers();
  const hold = vi.fn();
  render(<HoldButton onHold={hold}>Hold to restart mercy</HoldButton>);
  const button = screen.getByRole('button');
  fireEvent.pointerDown(button, { pointerId: 1 });
  fireEvent.pointerDown(button, { pointerId: 2 });
  fireEvent.pointerUp(button, { pointerId: 1 });
  fireEvent.pointerUp(button, { pointerId: 2 });
  vi.advanceTimersByTime(5000);
  expect(hold).not.toHaveBeenCalled();
});

test('what he types while the PC still saves stays in the field', async () => {
  let saved!: () => void;
  render(<TextRow label="Name" value="a" onSave={() => new Promise<void>((done) => { saved = done; })} />);
  const field = screen.getByLabelText<HTMLInputElement>('Name');
  fireEvent.change(field, { target: { value: 'b' } });
  fireEvent.submit(field.closest('form')!);
  fireEvent.change(field, { target: { value: 'bc' } });
  await act(async () => { saved(); });
  expect(field.value).toBe('bc');
  expect(screen.getByRole('button', { name: 'Save' })).toBeTruthy();
});

test('the handler of the page stands on "Try again" itself, as on that of an error', async () => {
  vi.useFakeTimers();
  const again = vi.fn();
  renderArea(<Loading onRetry={again} />);
  await act(async () => { vi.advanceTimersByTime(10_000); });
  const button: any = screen.getByRole('button', { name: 'Try again' });
  // The press tool reads it there, off the component around the button (qa/kinds.mjs): else no page's own place is ever pressed.
  expect(button[Object.keys(button).find((key) => key.startsWith('__reactFiber$'))!].return.memoizedProps.onClick).toBe(again);
  fireEvent.click(button);
  expect(again).toHaveBeenCalledOnce();
  expect(screen.queryByText('mercy has not answered.')).toBeNull();
});

test('no bars stand where a PC is gone: it does not answer, and the bars come back while it is tried again', async () => {
  const { link } = renderArea(<Loading />);
  act(() => link.set({ state: 'offline' }));
  expect(screen.getByText('mercy does not answer.')).toBeTruthy();
  expect(screen.queryByRole('status')).toBeNull();
  act(() => link.set({ state: 'connecting' }));
  expect(await screen.findByRole('status', { name: 'Loading from mercy' })).toBeTruthy();
});

test('a question about a PC without a picture has its sign once at its head', () => {
  renderArea(<Sheet open onClose={() => {}} title="Restart mercy?" pc="mercy" asks>It takes a minute.</Sheet>);
  expect(screen.getByRole('dialog').querySelectorAll('header [data-shape]')).toHaveLength(1);
});

test('a name that is longer than a line may break between its parts, a short one stays whole, and what is read aloud is the same', () => {
  const pieces = (title: string) => {
    const { unmount } = renderArea(<Sheet open onClose={() => {}} title={title}>x</Sheet>);
    const found = [...screen.getByRole('heading', { name: title }).childNodes].filter(({ nodeName }) => nodeName === '#text').map(({ nodeValue }) => nodeValue);
    unmount();
    return found;
  };
  expect(pieces('Restart docketrun_flask_application.service now?')).toEqual(['Restart ', 'docketrun_', 'flask_', 'application.', 'service', ' now?']);
  expect(pieces('Restart gdm.service on mercy?')).toEqual(['Restart gdm.service on mercy?']);
});

test('after "Try again" it says again that the PC has not answered', async () => {
  vi.useFakeTimers();
  renderArea(<Loading />);
  await act(async () => { vi.advanceTimersByTime(10_000); });
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect(screen.queryByText('mercy has not answered.')).toBeNull();
  await act(async () => { vi.advanceTimersByTime(10_000); });
  expect(screen.queryByText('mercy has not answered.')).not.toBeNull();
});
