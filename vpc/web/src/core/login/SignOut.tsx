/** Signing this browser out (contracts 25.5): at this PC, or at every PC that it is connected to. */
import { IconLogout } from '@tabler/icons-react';
import { useState } from 'react';
import { Button } from '../kit/Button.tsx';
import { Row, Section } from '../kit/Rows.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { asVpcError } from '../net/error.ts';
import { getLinks } from '../state/app.ts';
import { signOut } from '../state/login.ts';
import { present, toast } from '../state/overlays.ts';
import type { Link } from '../types/link.ts';
import css from './login.module.css';

/** Asked first; on This app and on Home. */
export async function askSignOut(link: Link): Promise<void> {
  const all = await present<boolean | null>((done) => <Leave pc={link.pc.name} done={done} />);
  if (all === null) return;
  try {
    if (all) toast(...await signOut(false));
    else {
      await link.root('auth.signout', {});
      toast('Signed out.');
    }
  } catch (error) {
    toast(asVpcError(error).msg || 'That did not work.', 'warn');
  }
}

export const SignOutSection = ({ link }: { link: Link }) =>
  <Section><Row icon={IconLogout} title="Sign out" onClick={() => void askSignOut(link)} /></Section>;

function Leave({ pc, done }: { pc: string; done: (all: boolean | null) => void }) {
  const [open, setOpen] = useState(true);
  const [all, setAll] = useState(true);       // a computer that is not his: nothing of him stays signed in
  const close = (answer: boolean | null) => { setOpen(false); done(answer); };
  return (
    <Sheet open={open} onClose={() => close(null)} title={`Sign out of ${pc} on this device?`} pc={pc}>
      {getLinks().length > 1 && <label className={css.check}><input type="checkbox" checked={all} onChange={(event) => setAll(event.target.checked)} />On all my PCs</label>}
      <Button kind="primary" wide onClick={() => close(all)}>Sign out</Button>
    </Sheet>
  );
}
