import { Tile } from '../kit/Figures.tsx';
import { Screen } from '../kit/Screen.tsx';
import { formatTime } from '../lib/format.ts';
import type { Link } from '../types/link.ts';
import { Away } from './Away.tsx';
import css from './away.module.css';
import { figuresOf } from './Figures.tsx';
import { useFacts } from './useFacts.ts';

/** As on the overview of a PC that answers. Home keeps graphics last, so that two PCs have their rows on one line. */
const ORDER = ['CPU', 'Memory', 'Graphics', 'Temperature', 'Network', 'Disk'];

/** The overview of a PC that does not answer: what he can do about it, and what it said last. Nothing here can be switched. */
export function AwayPage({ link }: { link: Link }) {
  const facts = useFacts(link, false);
  const figures = figuresOf(facts).sort((a, b) => ORDER.indexOf(a.label) - ORDER.indexOf(b.label));
  return (
    <Screen>
      <Away link={link} />
      {facts.live && facts.at !== null && (
        <section className={css.last}>
          <h2>{`Load at ${formatTime(facts.at / 1000)}`}</h2>
          {figures.map(({ label, value }) => <Tile key={label} label={label} value={value} />)}
        </section>
      )}
    </Screen>
  );
}
