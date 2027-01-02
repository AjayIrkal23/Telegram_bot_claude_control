import { IconChevronLeft, IconDots, IconPlus, IconSearch } from '@tabler/icons-react';
import { Button, inTelegram, PcBadge, usePc, useLink, useSize, useSystem } from '../../../core/index.ts';
import { UnlockButton } from '../../../core/shell/UnlockButton.tsx';
import { back, usePath } from '../../../core/state/nav.ts';
import { usePane } from '../lib/pane.ts';
import { shortPath } from '../lib/words.ts';
import type { Ref } from '../types/files.ts';
import css from './head.module.css';
import { OtherPcs } from './OtherPcs.tsx';
import { PathTail } from './PathTail.tsx';
import { Way } from './Way.tsx';

/** The line above a folder: its name, on which PC and where, and what can be done here (null: not now). On a phone it takes the place of the line of the PC. */
export function FolderHead({ at, home, root, finding, onGo, onFind, onAdd, onMore }: {
  at: Ref; home?: string; root: boolean; finding: boolean; onGo: (to: Ref) => void; onFind: (() => void) | null; onAdd: (() => void) | null; onMore: (() => void) | null;
}) {
  const pc = usePc();
  const link = useLink();
  const path = usePath();
  const words = useSystem();
  const phone = useSize() === 'phone';
  const { beside } = usePane();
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
        <button type="button" className={css.names} disabled={!onMore} onClick={onMore ?? undefined}>
          <h1 data-cut>{name}</h1>
          <p data-cut><span>{who}</span>{!own && folder !== at.path && <>, <PathTail path={shortPath(folder, home, words)} inline /></>}</p>
        </button>
      ) : (
        <>
          <h1 data-cut data-long={name.length > 4 || undefined} title={at.path}>{name}</h1>
          <p className={css.who}>{who}</p>
          {!own && <Way at={at} home={home} onGo={onGo} above />}
        </>
      )}
      <div className={css.does}>
        {phone && link && <UnlockButton link={link} />}
        {onFind && <Button kind="plain" icon={IconSearch} label="Search here" pressed={finding} onClick={onFind} />}
        {onAdd && <Button kind="plain" icon={IconPlus} label="Add files or a folder" onClick={onAdd} />}
        {onMore && <Button kind="plain" icon={IconDots} label="More about this folder" onClick={onMore} />}
        {/* His home is home also where he came to it over a place: on the other PC its own files open. */}
        {phone && !beside && (!deeper || own) && <OtherPcs rest={['files']} />}
      </div>
    </header>
  );
}
