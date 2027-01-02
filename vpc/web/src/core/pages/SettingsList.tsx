import { absent } from '../act/texts.ts';
import { Row, Section } from '../kit/Rows.tsx';
import { Screen } from '../kit/Screen.tsx';
import { APP_NAME } from '../name.ts';
import { newBuild } from '../shell/newBuild.ts';
import { GROUPS } from '../shell/tabs.tsx';
import { getAreas } from '../state/app.ts';
import { useLinkState, usePc } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import { useSize } from '../state/size.ts';
import { serves } from '../system.ts';
import { awayText } from './Away.tsx';
import css from './pages.module.css';

/** The pages of the core itself, at the end of the list. */
export const CORE_PAGES = [
  { id: 'paired', title: 'Paired devices', words: 'phone browser connect remove code' },
  { id: 'activity', title: 'Activity', words: 'log audit history jobs' },
  { id: 'app', title: 'This app', words: 'version pin fingerprint haptics shortcuts install turn off' },
];

/** All pages of a PC in their groups. What its system does not have is not there; what it could have and lacks is greyed, with the reason. */
export function SettingsList({ selected }: { selected?: string }) {
  const pc = usePc();
  const session = useLinkState();
  const { caps, state } = session;
  const pages = getAreas().filter((area) => area.tab === 'settings' && serves(session, area.id));
  const known = state === 'ready' || state === 'locked';
  const group = ({ id, title }: (typeof GROUPS)[number]) => {
    const mine = pages.filter((area) => area.group === id);
    return mine.length > 0 && (
      <Section key={id} title={title}>
        {mine.map((area) => (
          <Row key={area.id} title={area.title} selected={selected === area.id} absent={known ? absent(area.needs, caps, pc, true) : null}
            value={area.Value && <area.Value />} onClick={() => go([pc.name, 'settings', area.id])} />
        ))}
      </Section>
    );
  };
  const phone = useSize() === 'phone';
  const fresh = Boolean(newBuild.use());
  return (
    <Screen wide>
      {/* On a phone the values at the side are all there is to see, and they are from before. A computer says it at its foot. */}
      {phone && state === 'offline' && <p className={css.since}>{awayText(pc.name, session, fresh)}</p>}
      <div className={css.groups}>
        <div>{GROUPS.slice(0, 2).map(group)}</div>
        <div>
          {GROUPS.slice(2).map(group)}
          <Section title={APP_NAME}>
            {CORE_PAGES.filter(({ id }) => serves(session, id)).map((page) => (
              <Row key={page.id} title={page.title} selected={selected === page.id} onClick={() => go([pc.name, 'settings', page.id])} />
            ))}
          </Section>
        </div>
      </div>
    </Screen>
  );
}
