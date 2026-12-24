import { IconActivity, IconDeviceMobile, IconInfoCircle } from '@tabler/icons-react';
import { absent } from '../act/texts.ts';
import { Row, Section } from '../kit/Rows.tsx';
import { Screen } from '../kit/Screen.tsx';
import { APP_NAME } from '../name.ts';
import { GROUPS } from '../shell/tabs.tsx';
import { getAreas } from '../state/app.ts';
import { useLinkState, usePc } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { serves } from '../system.ts';

/** The pages of the core itself, at the end of the list. */
export const CORE_PAGES = [
  { id: 'paired', title: 'Paired devices', icon: IconDeviceMobile, words: 'phone browser connect remove code' },
  { id: 'activity', title: 'Activity', icon: IconActivity, words: 'log audit history jobs' },
  { id: 'app', title: 'This app', icon: IconInfoCircle, words: 'version pin fingerprint haptics shortcuts install turn off' },
];

/** All pages of a PC in their groups. What its system does not have is not there; what it could have and lacks is greyed, with the reason. */
export function SettingsList({ selected }: { selected?: string }) {
  const pc = usePc();
  const session = useLinkState();
  const { caps, state } = session;
  const pages = getAreas().filter((area) => area.tab === 'settings' && serves(session, area.id));
  const known = state === 'ready' || state === 'locked';
  return (
    <Screen>
      {GROUPS.map((group) => {
        const mine = pages.filter((area) => area.group === group.id);
        if (!mine.length) return null;
        return (
          <Section key={group.id} title={group.title}>
            {mine.map((area) => (
              <Row key={area.id} icon={area.icon} title={area.title} selected={selected === area.id} absent={known ? absent(area.needs, caps, pc) : null}
                onClick={() => go([pc.name, 'settings', area.id])} />
            ))}
          </Section>
        );
      })}
      <Section title={APP_NAME}>
        {CORE_PAGES.filter(({ id }) => serves(session, id)).map((page) => (
          <Row key={page.id} icon={page.icon} title={page.title} selected={selected === page.id} onClick={() => go([pc.name, 'settings', page.id])} />
        ))}
      </Section>
    </Screen>
  );
}
