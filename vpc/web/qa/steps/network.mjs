// What no press reaches on the pages of Network: a form that is sent with Enter, a field that is saved, a file that is picked.
const at = 'src/areas/network/';
const step = (scene, run) => Object.assign(async (page, world) => { await run(page, world); await world.settle(); }, { scene });
const saves = (label, text) => async (page) => {
  await page.getByLabel(label, { exact: true }).fill(text);
  await page.getByRole('button', { name: 'Save', exact: true }).click();
};

export const steps = {
  // The button of this sheet stands beside its form, so only Enter in a field sends the form itself.
  [`${at}AddressSheets.tsx#IpSheet/Form.onSend[0]`]: step('address-sheet', (page) => page.locator('dialog[open]').getByLabel('Address', { exact: true }).press('Enter')),
  [`${at}ProxyPage.tsx#Settings/TextRow.onSave[0]`]: step('proxy', saves('HTTPS (name:port)', 'proxy.example.internal:3128')),
  [`${at}ProxyPage.tsx#Settings/TextRow.onSave[1]`]: step('proxy-automatic', saves('Address of the settings file', 'http://proxy.example.internal/proxy.pac')),
  [`${at}VpnImport.tsx#VpnImport/input.onChange[0]`]: step('vpn', (page) =>
    page.getByLabel('VPN file').setInputFiles({ name: 'office.conf', mimeType: 'text/plain', buffer: Buffer.from('[Interface]\n') })),
};
