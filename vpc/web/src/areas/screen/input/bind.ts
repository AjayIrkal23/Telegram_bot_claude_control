import { haptic } from '../../../core/index.ts';
import type { Hands } from './hands.ts';
import { Typing } from './typing.ts';

/** Joins the events of the page to `Hands`. Every function here returns the one that takes the listeners off again. */
type Off = () => void;

function listen(target: EventTarget, events: Record<string, (event: any) => void>, options: AddEventListenerOptions = { passive: false }): Off {
  for (const [name, heard] of Object.entries(events)) target.addEventListener(name, heard, options);
  return () => { for (const [name, heard] of Object.entries(events)) target.removeEventListener(name, heard, options); };
}
const never = (event: Event) => event.preventDefault();

/** The picture (`picture`), or the mouse area of a phone. */
export function bindSurface(element: HTMLElement, hands: Hands, picture: boolean, focus: () => void): Off {
  const { surface, gestures, mouse } = hands;
  const own = new Set<number>();                                     // fingers that began here: one from elsewhere means nothing
  const isMouse = (event: PointerEvent) => event.pointerType !== 'touch';
  const mouseMoved = (event: PointerEvent) => {
    if (!picture || hands.looks) return;
    surface.mouse(!mouse.relative);
    mouse.move({ ...surface.inBox(event), dx: event.movementX, dy: event.movementY, buttons: event.buttons });
  };
  const moved = (event: PointerEvent) => {
    if (isMouse(event)) { mouseMoved(event); return; }
    if (!own.has(event.pointerId)) return;
    const { x, y } = surface.inBox(event);
    gestures.move(event.pointerId, x, y, event.timeStamp);
  };
  const lost = (event: PointerEvent) => {
    if (isMouse(event)) mouse.lost();
    else if (own.delete(event.pointerId)) { own.clear(); gestures.cancel(); }
  };
  return listen(element, {
    pointerenter: () => surface.measure(),
    pointerdown: (event: PointerEvent) => {
      surface.measure();
      try { if (!mouse.relative) element.setPointerCapture(event.pointerId); } catch { /* it is up again already */ }
      if (isMouse(event)) { if (picture) focus(); mouseMoved(event); return; }
      event.preventDefault();                                        // no click after it, and the phone's keyboard stays
      surface.mouse(false);
      if (!gestures.busy) { hands.onPicture = picture; own.clear(); }
      own.add(event.pointerId);
      const { x, y } = surface.inBox(event);
      gestures.start(event.pointerId, x, y, event.timeStamp);
    },
    pointermove: moved,
    // Chrome: up to a whole picture earlier than `pointermove`, which then says the same place again. A caught mouse says ways, and one way must not count twice.
    pointerrawupdate: (event: PointerEvent) => { if (!mouse.relative) moved(event); },
    pointerup: (event: PointerEvent) => {
      if (isMouse(event)) mouseMoved(event);
      else if (own.delete(event.pointerId)) gestures.end(event.pointerId, event.timeStamp);
    },
    pointercancel: lost,
    lostpointercapture: lost,
    wheel: (event: WheelEvent) => {
      event.preventDefault();
      if (!hands.looks || event.ctrlKey) mouse.wheel(event, surface.inBox(event));
    },
    // Without these an iPhone scrolls, enlarges and offers to copy, and a browser goes back with the side button of a mouse.
    touchstart: never, touchmove: never, gesturestart: never, gesturechange: never,
    mousedown: never, mouseup: never, auxclick: never, contextmenu: never, dragstart: never, selectstart: never,
  });
}

/** [Left] or [Right] of the mouse area: a real button, down for as long as the finger that pressed it is on the glass, also when it slides off. */
export function bindButton(element: HTMLElement, hands: Hands, button: number): Off {
  const { clicks } = hands;
  let finger: number | null = null;
  const freed = () => { finger = null; delete element.dataset.down; };
  const lift = (event: PointerEvent) => {
    if (event.pointerId !== finger) return;
    freed();
    clicks.lift(button);
  };
  const off = listen(element, {
    pointerdown: (event: PointerEvent) => {
      event.preventDefault();
      if (finger !== null || hands.looks || event.button > 0) return;
      try { element.setPointerCapture(event.pointerId); } catch { /* it is up again already */ }
      finger = event.pointerId;
      element.dataset.down = 'true';
      haptic('light');
      clicks.press(button, freed);
    },
    pointerup: lift, pointercancel: lift, lostpointercapture: lift,
    click: (event: MouseEvent) => { if (!event.detail && !hands.looks) clicks.click(button); },      // Enter, or a screen reader
    touchstart: never, touchmove: never, gesturestart: never, mousedown: never, contextmenu: never, selectstart: never,
  });
  return () => { off(); freed(); clicks.lift(button); };
}

/** The unseen field that has the keyboard, on a phone and on a computer. */
export function bindField(field: HTMLTextAreaElement, hands: Hands, paste: (text: string) => void): Off {
  const { typing, keys } = hands;
  return listen(field, {
    focus: () => hands.focus(true),
    blur: () => hands.focus(false),
    keydown: (event: KeyboardEvent) => {
      if (hands.looks) return;
      if (!hands.byText) { keys.down(event); return; }
      const code = Typing.named(event);
      if (!code) return;
      never(event);
      hands.tap(code, [event.ctrlKey && 'ControlLeft', event.altKey && 'AltLeft', event.metaKey && 'MetaLeft', event.shiftKey && 'ShiftLeft'].filter((one) => one !== false));
    },
    keyup: (event: KeyboardEvent) => { if (!hands.byText) keys.up(event); },
    input: (event: InputEvent) => typing.read(event.isComposing),
    compositionstart: () => typing.start(),
    compositionend: () => typing.end(),
    paste: (event: ClipboardEvent) => {
      never(event);
      const text = event.clipboardData?.getData('text/plain');
      if (text) paste(text);
    },
  });
}
