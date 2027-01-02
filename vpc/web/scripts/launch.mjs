// The pictures that an iPhone or iPad shows while the installed app opens. iOS takes one only when it matches the screen to the point,
// so every screen that runs a version with web push (16.4) stands here. prebuild.mjs draws them from icons/icon.svg, manifests.mjs
// names them in the page of the browser.

/** Width and height in points (portrait), pixels to a point, and `pad`: it is also opened lying down. */
export const SCREENS = [
  [440, 956, 3], [430, 932, 3], [428, 926, 3], [420, 912, 3], [414, 896, 3], [414, 896, 2], [414, 736, 3], [402, 874, 3],
  [393, 852, 3], [390, 844, 3], [375, 812, 3], [375, 667, 2],
  [1032, 1376, 2, 'pad'], [1024, 1366, 2, 'pad'], [834, 1210, 2, 'pad'], [834, 1194, 2, 'pad'], [834, 1112, 2, 'pad'],
  [820, 1180, 2, 'pad'], [810, 1080, 2, 'pad'], [768, 1024, 2, 'pad'], [744, 1133, 2, 'pad'],
];

/** `--page` of styles/tokens.css, so that the app comes out of the picture without a flash. */
export const GROUNDS = { light: '#f6f6f7', dark: '#17181a' };

/** The mark stands as large on every screen, in points. */
export const MARK = 128;

export const launchPictures = () => SCREENS.flatMap(([across, down, scale, pad]) => (pad ? ['portrait', 'landscape'] : ['portrait'])
  .flatMap((orientation) => Object.entries(GROUNDS).map(([theme, ground]) => {
    const [width, height] = (orientation === 'portrait' ? [across, down] : [down, across]).map((points) => points * scale);
    return {
      file: `launch/${width}x${height}-${theme}.png`, width, height, mark: MARK * scale, ground,
      // Apple's device-width and device-height stay those of the upright screen when it lies down.
      media: `(prefers-color-scheme: ${theme}) and (device-width: ${across}px) and (device-height: ${down}px) and `
        + `(-webkit-device-pixel-ratio: ${scale}) and (orientation: ${orientation})`,
    };
  })));

/** The page with a line for each picture at the end of its head. */
export function withLaunchPictures(html) {
  if (!html.includes('</head>')) throw new Error('the page has no </head> for the launch pictures');
  const links = launchPictures().map(({ file, media }) => `<link rel="apple-touch-startup-image" media="${media}" href="/icons/${file}" />`);
  return html.replace('</head>', () => `  ${links.join('\n    ')}\n  </head>`);
}
