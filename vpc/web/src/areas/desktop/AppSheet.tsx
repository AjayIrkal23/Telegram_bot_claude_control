import { useEffect, useState } from 'react';
import { Button, Loading, Row, Section, Sheet, Toggle, useAct, usePc, useSession, useSystem, type SettingRow } from '../../core/index.ts';
import type { App, Permissions } from './types.ts';
import css from './desktop.module.css';

const TABLE_WORDS: Record<string, string> = {
  background: 'Run in the background', screenshot: 'Take screenshots', wallpaper: 'Change the background picture',
  'shortcuts-inhibitor': 'Take over keyboard shortcuts', camera: 'Camera', microphone: 'Microphone', speakers: 'Speakers', location: 'Location',
};

/** One app: open it, open something with it, start it at login, make it the default, and what it may do. */
export function AppSheet({ app, defaults, onClose, reload }: { app: App; defaults: SettingRow[]; onClose: () => void; reload: () => void }) {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  const { path } = useSystem();
  const [target, setTarget] = useState('');
  const [permissions, setPermissions] = useState<Permissions | null>(null);
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    let mine = true;
    act('apps.permissions', { id: app.id }, { quiet: true }).then((found: Permissions) => { if (mine) setPermissions(found); }, () => {});
    return () => { mine = false; };
  }, [act, app.id, turn]);
  const again = () => setTurn((n) => n + 1);
  const web = /^https?:\/\//.test(target);
  const openWith = async () => {
    if (web) await act('apps.open', { target });
    else await act('apps.launch', { id: app.id, paths: [target] });
    setTarget('');
  };
  const kinds = defaults.filter((row) => row.id.startsWith('default.') && row.options?.some((o) => o.v === app.id));
  const none = permissions && !permissions.portal.length && !permissions.snap.length;

  return (
    <Sheet open onClose={onClose} title={app.name} pc={pc.name}>
      {actions.has('apps.launch') && (
        <div className={css.buttons}>
          <Button kind="primary" onClick={() => act('apps.launch', { id: app.id })}>Open</Button>
        </div>
      )}
      <form className={css.form} onSubmit={(event) => { event.preventDefault(); void openWith().catch(() => {}); }}>
        <input value={target} onChange={(event) => setTarget(event.target.value)} aria-label="File or web address" placeholder="File or web address"
          maxLength={2000} autoCapitalize="off" spellCheck={false} />
        <Button submit disabled={!(web || path.isAbsolute(target))}>Open this</Button>
      </form>
      <Section>
        <Row title="Start at login" end={<Toggle label="Start at login" checked={app.autostart}
          onChange={async (on) => { await act('apps.autostart', { id: app.id, on }, { vars: { name: app.name } }); reload(); }} />} />
        {kinds.map((row) => (
          <Row key={row.id} title={`Default for ${row.label.toLowerCase()}`} value={row.value === app.id ? 'Yes' : undefined}
            end={row.value === app.id ? undefined : <Button onClick={async () => { await act('apps.default', { type: row.id.slice(8), id: app.id }); reload(); }}>Make default</Button>} />
        ))}
      </Section>
      {!permissions && <Loading />}
      {none && <p className={css.note}>This app has not asked for anything yet.</p>}
      {permissions && !none && (
        <Section title="Permissions">
          {permissions.portal.map((p) => (
            <Row key={`${p.table}${p.id}`} title={TABLE_WORDS[p.id] ?? p.id}
              end={<Toggle label={TABLE_WORDS[p.id] ?? p.id} checked={p.allow}
                onChange={async (allow) => { await act('apps.permission', { app: p.app, table: p.table, id: p.id, allow }, { vars: { app: app.name } }); again(); }} />} />
          ))}
          {permissions.snap.map((plug) => (
            <Row key={plug.plug} title={plug.plug}
              end={<Toggle label={plug.plug} checked={plug.connected}
                onChange={async (on) => { await act('apps.snap_connect', { snap: plug.snap, plug: plug.plug, on }); again(); }} />} />
          ))}
        </Section>
      )}
    </Sheet>
  );
}
