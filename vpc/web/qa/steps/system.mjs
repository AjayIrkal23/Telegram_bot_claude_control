// What no scene of the System pages shows by a press: what comes after an action, after a failure, or once a field is filled.
const at = 'src/areas/system/';

/** The topic the page reads fails after its first values. */
const fails = (topic) => async (page, { pcs, settle }) => {
  const asked = (message) => message.t === 'sub' && message.topic === topic;
  const fake = Object.values(pcs).find((one) => one.heard.some(asked));          // the PC of the scene: it alone was asked
  fake.send({ t: 'res', id: fake.heard.findLast(asked).id, ok: false, code: 'failed', msg: `Something went wrong on ${fake.pc.name}. The log of vpc-agent says what.` });
  await settle();
};
const step = (scene, run) => Object.assign(run, { scene });
const list = (page) => page.getByRole('list', { name: 'Journal' });

export const steps = {
  // "Force end" comes 5 s after an "End" that the program did not obey.
  [`${at}ProcessSheet.tsx#ProcessSheet/Button.onClick[1]`]: step('process-sheet-service', async (page, { settle }) => {
    await page.getByRole('button', { name: 'End', exact: true }).click();
    await settle();
    await page.locator('dialog[open]').last().getByRole('button', { name: /^End / }).click();          // the yes of Telegram's popup
    await page.waitForTimeout(6000);
    await settle();
  }),
  [`${at}LogList.tsx#LogList/div.onScrollCapture[0]`]: step('logs', async (page, { settle }) => {
    await list(page).evaluate((box) => { box.scrollTop = box.scrollHeight / 2; });
    await settle();
  }),
  [`${at}LogList.tsx#LogList/Button.onClick[0]`]: step('logs', async (page, { settle }) => {
    await list(page).evaluate((box) => { box.scrollTop = 0; });
    await settle();
  }),
  [`${at}Trouble.tsx#Trouble/Button.onClick[0]`]: step('service-sheet-locks', async () => {}),          // the PC really locks itself: only then is there something to unlock
  [`${at}Trouble.tsx#Trouble/Button.onClick[1]`]: step('users', fails('users')),
  [`${at}UserSheets.tsx#AddUserSheet/Button.onClick[0]`]: step('user-add', async (page, { settle }) => {
    await page.getByLabel('Short name').fill('anna');
    await page.getByLabel('Full name').fill('Anna');
    await page.getByLabel('Password').fill('a long pass word');
    await settle();
  }),
  [`${at}UserSheets.tsx#AddUserSheet/form.onSubmit[0]`]: step('user-add', async (page, { settle }) => {
    await page.getByLabel('Short name').fill('anna');
    await page.getByLabel('Password').fill('a long pass word');
    await page.getByLabel('Password').press('Enter');
    await settle();
  }),
  [`${at}UserSheets.tsx#UserSheet/form.onSubmit[0]`]: step('user-sheet', async (page, { settle }) => {
    await page.getByLabel('New password').fill('a long pass word');
    await page.getByLabel('New password').press('Enter');
    await settle();
  }),
  // What a row, a choice or a field of the kit hands on to the page is not found as a control of the page: it is taken here.
  [`${at}OtherUpdates.tsx#OtherUpdates/Row.onClick[0]`]: step('updates-classic', async (page, { settle }) => {
    await page.getByRole('button', { name: /firefox/ }).click();
    await settle();
  }),
  [`${at}OtherUpdates.tsx#OtherUpdates/Row.onClick[1]`]: step('updates-classic', async (page, { settle }) => {
    await page.getByRole('button', { name: /UEFI revocation/ }).click();
    await settle();
  }),
  [`${at}PowerPage.tsx#PowerPage/Choice.onChange[0]`]: step('power', async (page, { settle }) => {
    await page.getByRole('button', { name: /^When/ }).click();
    await page.locator('dialog[open]').getByRole('radio', { checked: false }).first().click();
    await settle();
  }),
  [`${at}ServicesPage.tsx#ServicesPage/SearchField.onChange[0]`]: step('services', async (page, { settle }) => {
    await page.getByRole('searchbox').fill('net');
    await settle();
  }),
  [`${at}ProgramSheet.tsx#ProgramSheet/TextRow.onSave[0]`]: step('updates-none', async (page, { settle }) => {
    await page.getByRole('button', { name: 'Install a program' }).click();
    await page.getByLabel('Name of the program').fill('htop');
    await page.getByRole('button', { name: 'Check', exact: true }).click();
    await settle();
  }),
};
