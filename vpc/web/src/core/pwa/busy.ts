import { useSyncExternalStore } from 'react';

/** What a dialog that comes by itself would get in the way of: a sheet that is open, or a field that he types in. */
export function busyWith(): 'sheet' | 'typing' | null {
  if (document.querySelector('dialog[open]')) return 'sheet';
  return document.activeElement?.matches('textarea, select, [contenteditable]:not([contenteditable="false"]), input:not([type="checkbox"], [type="radio"], [type="range"])')
    ? 'typing' : null;
}

const listeners = new Set<() => void>();
const tell = () => listeners.forEach((listener) => listener());
/** While focus moves from one field to the next, for a moment nothing has it. */
const soon = () => window.setTimeout(tell, 0);
let observer: MutationObserver | null = null;

function subscribe(listener: () => void): () => void {
  if (!listeners.size) {
    observer = new MutationObserver(tell);
    observer.observe(document.body, { childList: true });                                         // sheets stand in the body
    observer.observe(document.documentElement, { subtree: true, attributes: true, attributeFilter: ['open'] });
    document.addEventListener('focusin', soon);
    document.addEventListener('focusout', soon);
  }
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (listeners.size) return;
    observer?.disconnect();
    document.removeEventListener('focusin', soon);
    document.removeEventListener('focusout', soon);
  };
}

export const useBusyWith = () => useSyncExternalStore(subscribe, busyWith);

/** Resolves as soon as nothing has been in the way for a moment. */
export function calm(forMs = 600): Promise<void> {
  return new Promise((done) => {
    let since = Date.now();
    const timer = window.setInterval(() => {
      if (busyWith()) since = Date.now();
      else if (Date.now() - since >= forMs) { clearInterval(timer); done(); }
    }, 100);
  });
}
