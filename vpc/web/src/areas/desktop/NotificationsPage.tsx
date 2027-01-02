import { IconSend } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, go, Row, Screen, Section, SettingRows, Sheet, useAct, usePc, useSession } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { NoAnswer } from '../overview/Unread.tsx';
import { useNever } from '../overview/useNever.ts';
import { FreshRows, useRowList } from './FreshRows.tsx';
import { useSubmit } from './useSubmit.ts';
import css from './desktop.module.css';

const COMMON = ['dnd', 'lockscreen', 'sounds', 'forward'];
/** The switches of one app: its sheet has its name already, so a row says only which part it is. */
const PARTS: Record<string, string> = {
  enable: 'Notifications', sound: 'Sound', banners: 'Pop-ups', expand: 'Shown in full', lock: 'On the lock screen', details: 'Text on the lock screen',
};

export function NotificationsPage() {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  const { rows } = useRowList('notifications');
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const [open, setOpen] = useState<{ child: string; name: string } | null>(null);
  const programs = (rows ?? []).filter((row) => row.id.startsWith('app.') && row.id.endsWith('.enable'))
    // The PC cuts a long label, so the words after the name may be there only in part.
    .map((row) => ({ child: row.id.split('.')[1], name: row.label.replace(/: [^:]*$/, ''), on: Boolean(row.value) }));
  const { busy, onSubmit } = useSubmit(async () => {
    await act('notify.send', { title: title.trim(), text });
    setTitle('');
    setText('');
  });
  return (
    <Screen title="Notifications">
      {useNever() ? <NoAnswer /> : <Silent />}
      <FreshRows panel="notifications" ids={COMMON} />
      <Section>
        <Row title="Notifications on a phone" note="Chosen on that phone, under This app." onClick={() => go([pc.name, 'settings', 'app'])} />
      </Section>
      {actions.has('notify.send') && (
        <Section title={`Send one to ${pc.name}`}>
          <form className={css.form} onSubmit={onSubmit}>
            <input value={title} onChange={(e) => setTitle(e.target.value)} aria-label="Title" placeholder="Title" maxLength={120} />
            <textarea value={text} onChange={(e) => setText(e.target.value)} aria-label="Text" placeholder="Text" maxLength={1000} rows={2} />
            <Button submit icon={IconSend} busy={busy} disabled={!title.trim()}>Send</Button>
          </form>
        </Section>
      )}
      {programs.length > 0 && (
        <Section title="Each app">
          {programs.map((program) => (
            <Row key={program.child} title={program.name} value={program.on ? 'On' : 'Off'} onClick={() => setOpen(program)} />
          ))}
        </Section>
      )}
      {open && (
        <Sheet open onClose={() => setOpen(null)} title={open.name} pc={pc.name}>
          <i className={css.named} hidden />
          <SettingRows panel="notifications" ids={Object.keys(PARTS).map((part) => `app.${open.child}.${part}`)}
            title={(row) => PARTS[row.id.slice(row.id.lastIndexOf('.') + 1)] ?? row.label} />
        </Sheet>
      )}
    </Screen>
  );
}
