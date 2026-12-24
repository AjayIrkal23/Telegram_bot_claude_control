import { Button, go, usePc } from '../../../core/index.ts';
import css from '../claude.module.css';
import { hasArea } from '../lib/reach.ts';

/** The name of a project, its folder, and the way into the editor with the folder open (contracts 23). */
export function Head({ label, folder }: { label: string; folder?: string }) {
  const pc = usePc();
  return (
    <header className={css.head}>
      <div>
        <h2>{label}</h2>
        {folder && <p>{folder}</p>}
      </div>
      {folder && hasArea('code') && <Button onClick={() => go([pc.name, 'files', 'code', folder])}>Code</Button>}
    </header>
  );
}
