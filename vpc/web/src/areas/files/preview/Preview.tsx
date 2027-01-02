import { IconChevronLeft, IconChevronRight } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import { Button, Empty, formatBytes, Loading, useAct, type VpcError } from '../../../core/index.ts';
import { useFilesAct } from '../hooks/useFiles.ts';
import { one } from '../lib/refs.ts';
import { noteOf } from '../lib/words.ts';
import type { Item, Piece, Stat } from '../types/files.ts';
import css from './preview.module.css';
import { PIECE, TextView } from './TextView.tsx';

export type Seen = 'unknown' | 'text' | 'picture' | 'nothing';
const PICTURE = /^(image|video)\/|^application\/pdf$/;

/** A picture, the pages of a PDF, one picture of a film, or the text itself. A picture is made on the PC, as himself: as root there is only text. */
export function Preview({ item, root, onSeen }: { item: Item; root: boolean; onSeen: (seen: Seen) => void }) {
  const run = useFilesAct(root);
  const act = useAct();
  const [picture, setPicture] = useState<{ data_url: string; pages?: number } | null>(null);
  const [text, setText] = useState<Piece | null>(null);
  const [none, setNone] = useState('');
  const [page, setPage] = useState(1);
  const [turning, setTurning] = useState(false);
  const told = useRef(onSeen);
  told.current = onSeen;

  useEffect(() => {
    let over = false;
    const say = (seen: Seen, show: () => void) => { if (!over) { show(); told.current(seen); } };
    const draw = async () => { const made = await act('files.preview', one('path', item.ref), { quiet: true }); say('picture', () => setPicture(made)); };
    const read = async (): Promise<boolean> => {
      const piece: Piece = await run('read', { ...one('path', item.ref), offset: 0, limit: PIECE, tail: false }, { quiet: true });
      if (piece.binary) return false;
      say('text', () => setText(piece));
      return true;
    };
    void (async () => {
      try {
        const { mime }: Stat = await run('stat', one('path', item.ref), { quiet: true });
        let drawn: unknown = null;                               // why there is no picture, should there be nothing else either
        if (!root && PICTURE.test(mime)) { try { await draw(); return; } catch (failed) { drawn = failed; /* a picture that no program can read may still be text */ } }
        if (await read()) return;
        if (root || PICTURE.test(mime)) throw drawn;
        await draw();                                            // the desktop may have made one, of a document for example
      } catch (failed) {
        const error = failed as VpcError | null;
        say('nothing', () => setNone(error && error.extra?.reason !== 'none' ? error.msg : 'There is nothing to see of this kind of file.'));
      }
    })();
    return () => { over = true; };
  }, [act, run, root, item]);

  // He asked for this page: what goes wrong is said, unlike at the first look, which the sheet draws itself.
  const turn = async (to: number) => {
    setTurning(true);
    try { setPicture(await act('files.preview', { ...one('path', item.ref), page: to })); setPage(to); } finally { setTurning(false); }
  };
  const pages = picture?.pages ?? 1;
  return (
    <div className={css.preview}>
      <p className={css.note}>{noteOf(item)}</p>
      {!picture && !text && !none && <Loading shape="block" />}
      {none && <Empty text={none} />}
      {text && <TextView item={item} root={root} first={text} />}
      {picture && <div className={css.picture} aria-busy={turning || undefined}><img src={picture.data_url} alt={`${item.name}${pages > 1 ? `, page ${page}` : ''}`} /></div>}
      {pages > 1 && (
        <div className={css.pages}>
          <Button kind="plain" icon={IconChevronLeft} label="Page before" disabled={page < 2 || turning} onClick={() => turn(page - 1)} />
          <output>{`Page ${page} of ${pages}`}</output>
          <Button kind="plain" icon={IconChevronRight} label="Next page" disabled={page >= pages || turning} onClick={() => turn(page + 1)} />
        </div>
      )}
      {item.size === 0 && text && <p className={css.note}>{`The file is empty (${formatBytes(0)}).`}</p>}
    </div>
  );
}
