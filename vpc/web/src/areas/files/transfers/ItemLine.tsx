import { IconCheck, IconPlayerPause, IconPlayerPlay, IconRefresh, IconX } from '@tabler/icons-react';
import { useRef, useState, type ReactNode } from 'react';
import { Button, toast } from '../../../core/index.ts';
import { brief } from '../lib/refs.ts';
import { AnotherFile } from './AnotherFile.tsx';
import { Bar } from './Bar.tsx';
import { rateOf } from './lib/rate.ts';
import { says } from './lib/words.ts';
import { Answers } from './Names.tsx';
import { answer, chooseAgain, pause, resume, retry, stop } from './queue/control.ts';
import css from './transfers.module.css';
import type { Item } from './types.ts';

type LineProps = { name: string; note?: ReactNode; detail?: string; part?: number; tone?: 'done' | 'wrong' | 'asks'; children?: ReactNode; below?: ReactNode };

/** One name with what is said about it, where it went (`detail`), its bar and what can be done. */
export function Line({ name, note, detail, part, tone, children, below }: LineProps) {
  return (
    <li className={css.line} data-tone={tone}>
      <div className={css.what}>
        <span className={css.name}>{name}</span>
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
  const { id, pc, dir, root, name, was, state, size, sent, error, file } = item;
  const field = useRef<HTMLInputElement>(null);
  const [other, setOther] = useState<File | null>(null);
  const lost = state === 'failed' && /Choose it again/.test(error);
  // A new size or time is no reason to ask: that is why it was lost.
  const chosen = (found: File | undefined) => {
    if (!found) return;
    if (found.name === file.name) chooseAgain(id, found); else setOther(found);
  };
  // The title of the line is the name it has on the PC. Where that is not the name it has here, one sentence says which of the two this is.
  const kept = was && (state === 'done' ? 'Lies there under this name. ' : CAN_WAIT.includes(state) || state === 'paused' ? 'Goes there under this name. ' : '');
  const note = <>{kept && <span>{kept}</span>}{says(item, state === 'runs' ? rateOf(`item ${id}`, sent) : 0)}</>;
  return (
    <Line name={name} note={note} part={SHOWS.includes(state) ? (size ? sent / size : 1) : undefined} tone={state === 'done' ? 'done' : state === 'failed' ? 'wrong' : state === 'taken' ? 'asks' : undefined}
      below={state === 'taken' && <Answers onSay={(policy) => answer(id, policy, false)} />}>
      {CAN_WAIT.includes(state) && <Button kind="plain" icon={IconPlayerPause} label={`Pause ${name}`} onClick={() => pause([id])} />}
      {state === 'paused' && <Button kind="plain" icon={IconPlayerPlay} label={`Go on with ${name}`} onClick={() => resume([id])} />}
      {(state === 'stopped' || (state === 'failed' && !lost)) && <Button kind="plain" icon={IconRefresh} label={`Try ${name} again`} onClick={() => retry([id])} />}
      {lost && <Button onClick={() => field.current?.click()}>Choose</Button>}
      {(CAN_WAIT.includes(state) || state === 'paused') && <Button kind="plain" icon={IconX} label={`Stop ${name}`} onClick={() => { stop([id]); toast(`Stopped ${brief(name)}.`, 'info', pc); }} />}
      {lost && <input ref={field} type="file" hidden aria-label={`${name} again`} onChange={({ target }) => { chosen(target.files?.[0]); target.value = ''; }} />}
      {lost && <AnotherFile file={other} name={file.name} pc={pc} dir={dir} root={root} onClose={() => setOther(null)} />}
    </Line>
  );
}
