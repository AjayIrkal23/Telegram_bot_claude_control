import { IconChevronLeft, IconDots, IconPlus, IconSearch } from '@tabler/icons-react';
import { Button, go, haptic, inTelegram, PcBadge, usePc, usePcs, useLink, useSize, useSystem } from '../../../core/index.ts';
import { UnlockButton } from '../../../core/shell/UnlockButton.tsx';
import { findLink } from '../../../core/state/app.ts';
import { back, usePath } from '../../../core/state/nav.ts';
import { usePane } from '../lib/pane.ts';
import { shortPath } from '../lib/words.ts';
import type { Ref } from '../types/files.ts';
import css from './head.module.css';
import { Way } from './Way.tsx';

/** The line above a folder: its name, on which PC and where, and what can be done here. On a phone it takes the place of the line of the PC. */
export function FolderHead({ at, home, root, finding, onGo, onFind, onAdd, onMore }: {
  at: Ref; home?: string; root: boolean; finding: boolean; onGo: (to: Ref) => void; onFind: () => void; onAdd: (() => void) | null; onMore: () => void;
}) {
  const pc = usePc();
  const link = useLink();
  const path = usePath();
  const words = useSystem();
  const phone = useSize() === 'phone';
  const { beside } = usePane();
  const others = usePcs().filter(({ name }) => name !== pc.name && findLink(name));
  const own = at.path === home && !root;
  const name = own ? 'Home' : words.path.name(at.path);
  const who = root ? `${words.asRoot} on ${pc.name}` : pc.name;
  const folder = words.path.folder(at.path);
  const deeper = path.length > 2;
  return (
    <header className={css.head} data-titled={phone || undefined} data-root={root || undefined}>
      {phone && deeper && !inTelegram && <Button kind="plain" icon={IconChevronLeft} label="Back" onClick={back} />}
      <PcBadge size={24} />
      {phone ? (
        <button type="button" className={css.names} onClick={onMore}>
          <h1 data-cut>{name}</h1>
          <p data-cut><span>{who}</span>{!own && folder !== at.path && `, ${shortPath(folder, home, words)}`}</p>
        </button>
      ) : (
        <>
          <h1 data-cut title={at.path}>{name}</h1>
          <p className={css.who}>{who}</p>
          {!own && <Way at={at} home={home} onGo={onGo} above />}
        </>
      )}
      <div className={css.does}>
        {phone && link && <UnlockButton link={link} />}
        <Button kind="plain" icon={IconSearch} label="Search here" pressed={finding} onClick={onFind} />
        {onAdd && <Button kind="plain" icon={IconPlus} label="Add files or a folder" onClick={onAdd} />}
        <Button kind="plain" icon={IconDots} label="More about this folder" onClick={onMore} />
        {phone && !deeper && !beside && others.map((other) => (
          <button key={other.name} type="button" className={css.other} aria-label={`Switch to ${other.name}`} title={`Switch to ${other.name}`} onClick={() => { haptic('selection'); go([other.name, ...path.slice(1)]); }}>
            <PcBadge pc={other} size={24} />
          </button>
        ))}
      </div>
    </header>
  );
}
