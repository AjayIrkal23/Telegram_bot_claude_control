// What no press of a button reaches: the microphone that the system mutes and gives back, the sound that it collects, and a
// socket that the PC ends without a word.
export const steps = {
  'src/areas/talk/line/line.ts#top/socket.on:close[0]': Object.assign(async (page, { settle }) => {
    await page.talkLine.close({ code: 1011 });
    await settle();
  }, { scene: 'talk-open' }),
  'src/areas/talk/sound/microphone.ts#attach/one.on:mute[0]': Object.assign(async (page, { settle }) => {
    await page.evaluate(() => window.muteMicrophone(true));
    await settle();
  }, { scene: 'talk-open' }),
  'src/areas/talk/sound/microphone.ts#attach/one.on:unmute[0]': Object.assign(async (page, { settle }) => {
    await page.evaluate(() => { window.muteMicrophone(true); window.muteMicrophone(false); });
    await settle();
  }, { scene: 'talk-open' }),
  'src/areas/talk/sound/microphone.ts#openMicrophone/node.port.onmessage[0]': Object.assign(async (page, { settle }) => {
    await page.evaluate(() => window.micPort.onmessage({ data: new Float32Array(960) }));
    await settle();
  }, { scene: 'talk-open' }),
};
