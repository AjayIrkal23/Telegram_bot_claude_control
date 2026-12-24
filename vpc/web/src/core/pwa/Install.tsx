import { IconCheck, IconDownload } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { Button } from '../kit/Button.tsx';
import { Row } from '../kit/Rows.tsx';
import { canInstall, install, installWay, type InstallWay } from '../shell/install.ts';
import { isPhone, openOutside } from '../telegram/telegram.ts';
import type { IconType } from '../types/area.ts';
import css from './pwa.module.css';

const NAME = 'Install as an app';
export const OFFERED = 'Opens like an app, full screen, with its own icon.';

const STEPS: Partial<Record<InstallWay, ReactNode[]>> = {
  ios: [
    <>Tap <b>Share</b>.</>, <>Tap <b>Add to Home Screen</b> and leave <b>Open as Web App</b> on.</>,
    <>Open <b>Assist</b> from the Home Screen and connect it there: the installed app has a key of its own.</>,
  ],
  mac: [<>Choose <b>File</b>, then <b>Add to Dock</b>.</>, <>Connect it there once: it has a key of its own.</>],
};

export function InstallSteps({ way }: { way: InstallWay }) {
  return <ol className={css.steps}>{STEPS[way]?.map((step, i) => <li key={i}>{step}</li>)}</ol>;
}

/** Inside Telegram: what it is, and the way to the browser under it, because a button beside so many words squeezes them. */
export function InBrowser({ icon, title, note }: { icon: IconType; title: string; note: string }) {
  return (
    <>
      <Row icon={icon} title={title} note={note} />
      <div className={css.under}><Button onClick={() => openOutside(`https://${window.location.host}/?view=app`)}>Open in browser</Button></div>
    </>
  );
}

/** The row on "This app": what this browser does, or the one next step (ui-shell.md 10.1). */
export function InstallRow() {
  const way = installWay(canInstall.use());
  switch (way) {
    case 'installed': return <Row icon={IconCheck} title={NAME} value="Installed" />;
    case 'offered': return <Row icon={IconDownload} title={NAME} note={OFFERED} end={<Button onClick={install}>Install</Button>} />;
    case 'telegram': return <InBrowser icon={IconDownload} title={NAME} note="As an app of its own: open it in the browser and install it there." />;
    case 'ios': case 'mac': return <><Row icon={IconDownload} title={NAME} /><div className={css.text}><InstallSteps way={way} /></div></>;
    case 'menu': return <Row icon={IconDownload} title={NAME} note={`In the menu of the browser: ${isPhone ? 'Install app, or Add to Home screen' : 'Install'}. If it is installed already, open it from your apps.`} />;
    case 'inside': return <Row icon={IconDownload} title={NAME} note={`This is a browser inside another app, which cannot install it. Open ${window.location.host} in ${/iPhone|iPad|Macintosh/.test(navigator.userAgent) ? 'Safari' : 'Chrome'}.`} />;
    default: return <Row icon={IconDownload} title={NAME} note="This browser cannot install it. Chrome and Edge can." />;
  }
}
