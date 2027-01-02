import { Button, Sheet } from '../../../core/index.ts';
import type { Ref } from '../types/files.ts';
import { pickedFiles } from './lib/tree.ts';
import { placeName } from './lib/words.ts';
import { send } from './queue/control.ts';
import css from './transfers.module.css';

type AnotherProps = { file: File | null; name: string; pc: string; dir: Ref; root?: boolean; onClose: () => void };

/** He was to choose `name` again and chose something else. That goes as a new file under its own name, so the PC asks when that is taken: the word he gave for the first one does not count for it. */
export function AnotherFile({ file, name, pc, dir, root, onClose }: AnotherProps) {
  const changed = file?.name === name;
  return (
    <Sheet open={file !== null} onClose={onClose} title={changed ? 'This file was changed' : 'That is another file'} pc={pc}
      actions={<><Button onClick={onClose}>Cancel</Button><Button kind="primary" onClick={() => { send(pickedFiles([file!]), { pc, dir, root }); onClose(); }}>Send it</Button></>}>
      <p className={css.name}><b>{file?.name}</b>{changed ? ' was changed since it was stopped. Sent now, it begins anew.' : <> is not <b>{name}</b>. {`It goes to ${placeName(pc, dir.path)} on ${pc} under its own name.`}</>}</p>
    </Sheet>
  );
}
