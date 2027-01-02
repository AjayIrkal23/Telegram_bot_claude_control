import { IconSearch } from '@tabler/icons-react';
import { Button, PcBadge, usePc, useSize } from '../../../core/index.ts';
import { openSearch } from '../../../core/search/open.ts';
import css from '../browse/head.module.css';
import { OtherPcs } from '../browse/OtherPcs.tsx';

/** The line that a folder has at its top, for the trash and the drives: without it the places below would jump up under his pointer. A phone has the line of the PC there. */
export function PlaceHead({ name }: { name: string }) {
  const pc = usePc();
  if (useSize() === 'phone') return null;
  return <header className={css.head}><PcBadge size={24} /><h1 data-cut>{name}</h1><p className={css.who}>{pc.name}</p></header>;
}

/** On a phone the trash has the line of a page with a name (kit/Screen.tsx) in place of the PC's: this is what the PC's line has besides. */
export function TrashActions() {
  return (
    <>
      <Button kind="plain" icon={IconSearch} label="Search everything" onClick={openSearch} />
      {/* Boxed, or the last sign would be drawn as a key with words. */}
      <div className={css.does}><OtherPcs rest={['files', 'trash']} /></div>
    </>
  );
}
