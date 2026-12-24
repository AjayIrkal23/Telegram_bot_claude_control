/**
 * A download from the other PC begins like a change of the page: while files are on their way, the browser would ask whether he wants to leave. Chrome tells the
 * listeners of this event in the order in which they came, also those for the capturing phase. So this one is there from the start (the strip loads it with the
 * app), before anything holds the page.
 */
let until = 0;
window.addEventListener('beforeunload', (event) => { if (Date.now() < until) event.stopImmediatePropagation(); });

const FOLLOWS_MS = 500;                      // some browsers send the event a moment after the click

export function withoutLeaving(click: () => void): void {
  until = Date.now() + FOLLOWS_MS;
  click();
}
