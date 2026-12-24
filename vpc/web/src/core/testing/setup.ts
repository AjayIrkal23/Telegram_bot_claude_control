import { cleanup } from '@testing-library/react';
import { afterEach, vi } from 'vitest';
import { closeSearch } from '../search/open.ts';
import { overlays, toasts } from '../state/overlays.ts';

/** What jsdom lacks and every page here uses. */
HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) { this.setAttribute('open', ''); };
HTMLDialogElement.prototype.show ??= function show(this: HTMLDialogElement) { this.setAttribute('open', ''); };
HTMLDialogElement.prototype.close ??= function close(this: HTMLDialogElement) { this.removeAttribute('open'); };
Element.prototype.scrollIntoView ??= () => {};
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
window.matchMedia ??= ((query: string) => ({ matches: false, media: query, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia;

afterEach(() => {
  cleanup();
  overlays.set([]);
  toasts.set([]);
  closeSearch();
  vi.useRealTimers();
  localStorage.clear();
  sessionStorage.clear();
});
