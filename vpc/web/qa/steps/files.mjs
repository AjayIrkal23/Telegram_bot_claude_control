// What no press can do with the files: a file that is dragged in, dropped or pasted, a finger that the phone takes away, and coming back to the page.
const HOOKS = 'src/areas/files/hooks';
const list = (page) => page.getByRole('list', { name: /^Files in/ }).first();
/** `type`: a drag or paste event that carries one file, sent on what stands at `target`. The upload that it starts keeps still: no door takes its bytes here. */
const carry = async (page, type, target) => {
  await page.route('**/up/**', () => new Promise(() => {}));
  await target.evaluate((node, name) => {
    const data = new DataTransfer();
    data.items.add(new File(['dropped by hand\n'], 'dropped.txt', { type: 'text/plain' }));
    const event = name === 'paste' ? new ClipboardEvent(name, { clipboardData: data, bubbles: true, cancelable: true })
      : new DragEvent(name, { dataTransfer: data, bubbles: true, cancelable: true });
    node.dispatchEvent(event);
  }, type);
};
const home = (step) => Object.assign(step, { scene: 'home' });

export const steps = {
  [`${HOOKS}/useDrop.ts#useDrop/handlers.onDragOver[0]`]: home(async (page) => carry(page, 'dragover', list(page))),
  [`${HOOKS}/useDrop.ts#useDrop/handlers.onDragLeave[0]`]: home(async (page) => { await carry(page, 'dragover', list(page)); await carry(page, 'dragleave', list(page)); }),
  [`${HOOKS}/useDrop.ts#useDrop/handlers.onDrop[0]`]: home(async (page) => carry(page, 'drop', list(page))),
  [`${HOOKS}/useDrop.ts#useDrop/document.on:paste[0]`]: home(async (page) => carry(page, 'paste', page.locator('body'))),
  // Claude and his own programs write in the same folders: whoever comes back sees what is there now.
  [`${HOOKS}/useFiles.ts#useFolder/document.on:visibilitychange[0]`]: home(async (page) => page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))),
  [`${HOOKS}/useLongPress.ts#useLongPress/handlers.onPointerCancel[0]`]: home(async (page) => list(page).getByRole('button').nth(1).dispatchEvent('pointercancel')),
};
