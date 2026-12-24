import { IconCheck, IconPlayerPause, IconPlayerPlay, IconRefresh, IconX } from '@tabler/icons-react';
import { useRef, type ReactNode } from 'react';
import { Button } from '../../../core/index.ts';
import { Bar } from './Bar.tsx';
import { rateOf } from './lib/rate.ts';
import { says } from './lib/words.ts';
import { Answers } from './Names.tsx';
import { answer, chooseAgain, pause, resume, retry, stop } from './queue/control.ts';
import css from './transfers.module.css';
import type { Item } from './types.ts';

type LineProps = { name: string; note?: ReactNode; detail?: string; part?: number; tone?: 'done' | 'wrong' | 'asks'; children?: ReactNode; below?: ReactNode };

/** One name with what is said about it, where it went (`detail`), its bar and what can be done. A long name takes two lines at most. */
export function Line({ name, note, detail, part, tone, children, below }: LineProps) {
  return (
    <li className={css.line} data-tone={tone}>
      <div className={css.what}>
        <span className={css.name} data-cut title={name}>{name}</span>
        {note && <span className={css.note}>{tone === 'done' && <IconCheck size={14} stroke={2.2} aria-hidden="true" />}{note}</span>}
        {detail && <span className={css.detail}>{detail}</span>}
      </div>
      {children && <div className={css.buttons}>{children}</div>}
      {part !== undefined && <Bar part={part} label={name} />}
      {below && <div className={css.answers}>{below}</div>}
    </li>
  );
}

const CAN_WAIT: readonly Item['state'][] = ['waits', 'runs', 'checks', 'again', 'locked'];
const SHOWS: readonly Item['state'][] = ['runs', 'checks', 'again', 'locked', 'paused'];

/** A file that goes from this device into a PC. */
export function ItemLine({ item }: { item: Item }) {
  const { id, name, was, state, size, sent, error } = item;
  const field = useRef<HTMLInputElement>(null);
  const lost = state === 'failed' && /Choose it again/.test(error);
  const note = <>{was && <span>{`${was} here. `}</span>}{says(item, state === 'runs' ? rateOf(`item ${id}`, sent) : 0)}</>;
  return (
    <Line name={name} note={note} part={SHOWS.includes(state) ? (size ? sent / size : 1) : undefined} tone={state === 'done' ? 'done' : state === 'failed' ? 'wrong' : state === 'taken' ? 'asks' : undefined}
      below={state === 'taken' && <Answers onSay={(policy) => answer(id, policy, false)} />}>
      {CAN_WAIT.includes(state) && <Button kind="plain" icon={IconPlayerPause} label={`Pause ${name}`} onClick={() => pause([id])} />}
      {state === 'paused' && <Button kind="plain" icon={IconPlayerPlay} label={`Go on with ${name}`} onClick={() => resume([id])} />}
      {(state === 'stopped' || (state === 'failed' && !lost)) && <Button kind="plain" icon={IconRefresh} label={`Try ${name} again`} onClick={() => retry([id])} />}
      {lost && <Button onClick={() => field.current?.click()}>Choose</Button>}
      {(CAN_WAIT.includes(state) || state === 'paused') && <Button kind="plain" icon={IconX} label={`Stop ${name}`} onClick={() => stop([id])} />}
      {lost && <input ref={field} type="file" hidden aria-label={`${name} again`} onChange={({ target }) => { if (target.files?.[0]) chooseAgain(id, target.files[0]); }} />}
    </Line>
  );
}
