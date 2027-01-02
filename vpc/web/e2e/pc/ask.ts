// The sheet of a step that asks first with a tap, for the scenarios of tests.md 2 that press many of them.
import type { Page } from '@playwright/test';

/**
 * The yes to the sentence that a step asks first. By the keyboard: a press within 400 ms of a sheet's opening, at the
 * place of the press before it, counts as a double tap and is dropped (core/kit/Sheet.tsx).
 */
export const yes = (page: Page, sentence: RegExp) =>
  page.getByRole('dialog').filter({ hasText: sentence }).getByRole('button', { name: sentence }).press('Enter');
