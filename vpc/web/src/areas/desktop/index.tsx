import {
  IconAccessible, IconAlignBoxBottomCenter, IconApps, IconAppWindow, IconBell, IconBrush, IconCalendarTime, IconClipboard, IconDeviceDesktop,
  IconFaceId, IconInfoCircle, IconKeyboard, IconLayoutGrid, IconLock, IconMouse, IconPalette, IconSearch, IconShare, IconUserCircle, IconWorld,
} from '@tabler/icons-react';
import type { AreaDef } from '../../core/index.ts';
import { AppsPage } from './AppsPage.tsx';
import { ClipboardPage } from './ClipboardPage.tsx';
import { DisplaysPage } from './DisplaysPage.tsx';
import { GuardPage } from './GuardPage.tsx';
import { KeyboardPage } from './KeyboardPage.tsx';
import { NotificationsPage } from './NotificationsPage.tsx';
import { DND, NIGHT } from './quick.tsx';
import { CLOCK, LANGUAGE, rowsPage } from './rowPages.tsx';
import { AboutValue, DisplaysValue, GuardValue, NotificationsValue } from './values.tsx';
import { WindowsPage } from './WindowsPage.tsx';

type More = Partial<AreaDef>;

/** A page of the Settings tab; `words` are what he would type to find it. */
const page = (group: AreaDef['group'], id: string, title: string, icon: AreaDef['icon'], order: number, words: string, Page: AreaDef['Page'], more: More = {}): AreaDef =>
  ({ id, tab: 'settings', group, title, icon, order, Page, search: [{ label: title, words, path: ['settings', id] }], ...more });
const device = page.bind(null, 'devices');
const system = page.bind(null, 'system');
const desk = page.bind(null, 'desktop');
const rows = (title: string, panel: string, ids?: string[]) => rowsPage(title, panel, ids);

const areas: AreaDef[] = [
  device('displays', 'Displays', IconDeviceDesktop, 330, 'monitor screen resolution scale rotate night light', DisplaysPage, { needs: ['desktop'], quick: NIGHT, Value: DisplaysValue }),
  device('mouse', 'Mouse', IconMouse, 380, 'touchpad pointer speed left handed scroll', rows('Mouse', 'mouse')),
  device('keyboard', 'Keyboard', IconKeyboard, 390, 'layout language typing shortcuts keys', KeyboardPage),
  system('datetime', 'Date and time', IconCalendarTime, 470, 'clock time zone ntp', rows('Date and time', 'region', CLOCK)),
  system('region', 'Region', IconWorld, 480, 'language formats locale', rows('Region', 'region', LANGUAGE)),
  system('about', 'About', IconInfoCircle, 490, 'version ubuntu hardware', rows('About', 'about'), { Value: AboutValue }),
  desk('appearance', 'Appearance', IconBrush, 500, 'theme dark light accent wallpaper background', rows('Appearance', 'appearance')),
  desk('dock', 'Dock', IconAlignBoxBottomCenter, 510, 'ubuntu desktop taskbar icons tiling', rows('Dock', 'dock')),
  desk('multitasking', 'Multitasking', IconLayoutGrid, 520, 'workspaces hot corner virtual desktops', rows('Multitasking', 'multitasking')),
  desk('notifications', 'Notifications', IconBell, 530, 'do not disturb popups forward', NotificationsPage, { quick: DND, Value: NotificationsValue }),
  desk('search', 'Search', IconSearch, 540, 'activities results folders', rows('Search', 'search')),
  desk('apps', 'Apps', IconApps, 550, 'programs software default permissions start open removable media autorun', AppsPage),
  desk('windows', 'Windows', IconAppWindow, 560, 'close force quit switch open', WindowsPage, { needs: ['desktop'] }),
  desk('clipboard', 'Clipboard', IconClipboard, 570, 'copy paste text', ClipboardPage, { needs: ['desktop'] }),
  desk('accessibility', 'Accessibility', IconAccessible, 580, 'zoom large text contrast sticky keys screen reader', rows('Accessibility', 'accessibility')),
  desk('privacy', 'Privacy', IconLock, 590, 'security wellbeing screen time breaks lock camera microphone history trash', rows('Privacy', 'privacy')),
  desk('sharing', 'Sharing', IconShare, 600, 'remote desktop media ssh name', rows('Sharing', 'sharing')),
  desk('color', 'Colour', IconPalette, 610, 'color profile icc monitor', rows('Colour', 'color')),
  desk('accounts', 'Online accounts', IconUserCircle, 620, 'google microsoft nextcloud', rows('Online accounts', 'accounts')),
  desk('guard', 'Face Guard', IconFaceId, 630, 'camera face lock unlock', GuardPage, { needs: ['face_guard'], Value: GuardValue }),
];
export default areas;
