// The keyboard of a phone says nothing when it goes: only the window grows. A turn makes it grow too.
import { renderHook } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { useRoom } from './useRoom.ts';

const own = [window.innerWidth, window.innerHeight];
const size = (width: number, height: number) => { Object.assign(window, { innerWidth: width, innerHeight: height }); window.dispatchEvent(new Event('resize')); };
const fields = () => [...document.querySelectorAll('input')];
beforeEach(() => { document.body.innerHTML = '<input><input>'; size(390, 844); fields()[0].focus(); });
afterEach(() => { document.body.innerHTML = ''; size(own[0], own[1]); });

it('says when the keyboard has gone, and not when a bar of the browser comes and goes', () => {
  const closed = vi.fn();
  renderHook(() => useRoom(true, true, closed));
  size(390, 500);
  size(390, 560);
  expect(closed).not.toHaveBeenCalled();
  size(390, 844);
  expect(closed).toHaveBeenCalledOnce();
});

it('keeps the cursor when he turns the phone while he types, or goes on in another field', () => {
  const closed = vi.fn();
  renderHook(() => useRoom(true, true, closed));
  size(844, 160);
  size(390, 500);
  expect(closed).not.toHaveBeenCalled();
  Object.assign(window, { innerHeight: 844 });          // it has grown, and says so only after he is in the other field
  fields()[1].focus();
  window.dispatchEvent(new Event('resize'));
  expect(closed).not.toHaveBeenCalled();
});

it('says it also when he has gone on to another field with the keyboard open', () => {
  const closed = vi.fn();
  renderHook(() => useRoom(true, true, closed));
  size(390, 500);
  fields()[1].focus();
  size(390, 844);
  expect(closed).toHaveBeenCalledOnce();
});
