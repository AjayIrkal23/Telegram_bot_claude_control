// How to reach what no scene of Overview shows by a press: the chart of the processor takes a finger that moves over it, and "Try again" comes late.
export const steps = {
  'src/areas/overview/Chart.tsx#Chart/element.on:kind[0]': async (page, { settle }) => {
    await page.getByRole('button', { name: /^CPU last/ }).click();
    await settle();
    const box = await page.locator('[role=img][aria-label^="CPU"]').first().boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 3, box.y + box.height / 2);
    await page.mouse.up();
  },
  // "Try again" stands there only after 10 s without an answer.
  'src/areas/overview/Unread.tsx#Unread/Loading.onRetry[0]': Object.assign(async (page) => {
    await page.getByRole('button', { name: 'Try again' }).first().click({ timeout: 13_000 });
  }, { scene: 'cpu-loading' }),
};
