/** What the tests of the device pages share. */
import { act, fireEvent, screen } from '@testing-library/react';
import type { renderArea } from '../../core/testing.tsx';

export const click = async (element: HTMLElement) => act(async () => { fireEvent.click(element); });
/** Waits for the control outside `act`: inside it React holds back the very update that is waited for. */
export const press = async (name: string | RegExp) => click(await screen.findByRole('button', { name }));
export const flip = async (name: string) => click(await screen.findByRole('switch', { name }));
export const last = (view: ReturnType<typeof renderArea>) => view.link.ran.filter((r) => !r.id.startsWith('files.')).at(-1);
/** A name that a stranger chose. */
export const evil = '<img src=x onerror=alert(1)>';
