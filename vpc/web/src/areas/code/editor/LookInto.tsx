import { useCallback, useEffect, useState } from 'react';
import { ErrorState, Loading, Sheet, useAct, useSystem, type VpcError } from '../../../core/index.ts';
import { brief } from '../../files/lib/refs.ts';
import { Preview } from '../../files/preview/Preview.tsx';
import type { Item } from '../../files/types/files.ts';
import { asError } from '../work/error.ts';

/** A file that the editor does not take, as the Files tab shows it: a picture, or its text in pieces with a search (ui-code.md 7). */
export default function LookInto({ pc, path, root, onClose }: { pc: string; path: string; root: boolean; onClose: () => void }) {
  const act = useAct();
  const name = useSystem().path.name(path);
  const [item, setItem] = useState<Item | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const read = useCallback(async () => {
    setError(null);
    try { setItem({ ...await act(root ? 'rfiles.stat' : 'files.stat', { path }, { quiet: true }), name, ref: { path } }); } catch (failed) { setError(asError(failed)); }
  }, [act, path, root, name]);
  useEffect(() => { void read(); }, [read]);
  return (
    <Sheet open wide onClose={onClose} title={brief(name)} pc={pc} danger={root}>
      {item ? <Preview item={item} root={root} onSeen={() => {}} /> : error ? <ErrorState error={error} onRetry={() => void read()} /> : <Loading shape="block" />}
    </Sheet>
  );
}
