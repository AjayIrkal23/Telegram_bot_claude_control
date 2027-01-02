/**
 * What the areas build against (contracts 17). How the parts are meant: `KIT.md` beside this file. Nothing here loads an area:
 * `loadAreas.ts` does that, for `main.tsx` alone, so that the tests of one area never run another.
 */
export type { Pc, PcName, Session } from './types/pc.ts';
export type { ActionMeta, SettingRow } from './types/registry.ts';
export type { AreaDef, Quick } from './types/area.ts';
export type { Job, LiveChange } from './types/wire.ts';
export { APP_NAME, APP_SHORT } from './name.ts';
export { VpcError } from './net/error.ts';

export { useActivity, useLink, useLinkState, useNow, usePc, usePcs, useSession, useTopic } from './state/hooks.ts';
export { getAreas } from './state/app.ts';
export { setPref, usePref } from './state/prefs.ts';
export { keep } from './state/keep.ts';
export type { SystemWords } from './types/system.ts';
export { useSystem } from './system.ts';
export { useAct } from './act/useAct.ts';
export { requestUnlock } from './act/unlock.tsx';
export { ticketSocket, url } from './net/address.ts';
export { go, replace } from './state/nav.ts';
export { holdPage } from './state/hold.ts';

export { Screen } from './kit/Screen.tsx';
export { Badge, Row, Section, Toggle } from './kit/Rows.tsx';
export { Choice, Segmented, TextRow } from './kit/Fields.tsx';
export { SearchField } from './kit/SearchField.tsx';
export { SliderRow } from './kit/Slider.tsx';
export { Meter, Spark, Tile } from './kit/Figures.tsx';
export { Button, HoldButton } from './kit/Button.tsx';
export { Sheet } from './kit/Sheet.tsx';
export { Empty, ErrorState, Loading } from './kit/States.tsx';
export { PcBadge, PcScope } from './kit/PcBadge.tsx';
export { KeyRow, QrCode, VirtualList } from './kit/Lists.tsx';
export { QuickGrid, QuickSwitch } from './kit/Quick.tsx';
export { SettingRows } from './settings/SettingRows.tsx';
export { useChanges } from './settings/useRows.ts';
export { toast } from './state/overlays.ts';
export { keepPicture } from './state/picture.ts';
export { useSize } from './state/size.ts';

export { inTelegram, isPhone, openOutside, saveFile, tg } from './telegram/telegram.ts';
export { haptic } from './telegram/haptic.ts';
export { useBackButton, useMainButton } from './telegram/buttons.ts';
export { formatAgo, formatBytes, formatDuration, formatRate, formatTime, formatWhen } from './lib/format.ts';
