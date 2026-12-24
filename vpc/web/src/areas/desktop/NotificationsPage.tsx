import { IconSend } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, go, Row, Screen, Section, SettingRows, Sheet, useAct, usePc, useSession } from '../../core/index.ts';
import { FreshRows, useRowList } from './FreshRows.tsx';
import css from './desktop.module.css';

const COMMON = ['dnd', 'lockscreen', 'sounds', 'forward'];
const PARTS = ['enable', 'sound', 'banners', 'expand', 'lock', 'details'];

export function NotificationsPage() {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  const { rows } = useRowList('notifications');
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const [open, setOpen] = useState<{ child: string; name: string } | null>(null);
  const programs = (rows ?? []).filter((row) => row.id.startsWith('app.') && row.id.endsWith('.enable'))
    .map((row) => ({ child: row.id.split('.')[1], name: row.label.replace(/: notifications$/, ''), on: Boolean(row.value) }));
  const send = async () => {
    await act('notify.send', { title: title.trim(), text });
    setTitle('');
    setText('');
  };
  return (
    <Screen title="Notifications">
      <FreshRows panel="notifications" ids={COMMON} />
      <Section>
        <Row title="Notifications on a phone" note="Chosen on that phone, under This app." onClick={() => go([pc.name, 'settings', 'app'])} />
      </Section>
      {actions.has('notify.send') && (
        <Section title={`Send one to ${pc.name}`}>
          <form className={css.form} onSubmit={(event) => { event.preventDefault(); void send().catch(() => {}); }}>
            <input value={title} onChange={(e) => setTitle(e.target.value)} aria-label="Title" placeholder="Title" maxLength={120} />
            <textarea value={text} onChange={(e) => setText(e.target.value)} aria-label="Text" placeholder="Text" maxLength={1000} rows={2} />
            <Button submit icon={IconSend} disabled={!title.trim()}>Send</Button>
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
      <Sheet open={open !== null} onClose={() => setOpen(null)} title={open?.name ?? ''} pc={pc.name}>
        {open && <SettingRows panel="notifications" ids={PARTS.map((part) => `app.${open.child}.${part}`)} />}
      </Sheet>
    </Screen>
  );
}
