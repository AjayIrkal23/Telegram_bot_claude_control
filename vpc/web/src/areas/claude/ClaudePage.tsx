import { Button, Empty, requestUnlock, Screen, Section, useLink, usePc, useSession } from '../../core/index.ts';
import css from './claude.module.css';
import { ProjectView } from './detail/ProjectView.tsx';
import { SessionView } from './detail/SessionView.tsx';
import { useQuery, useSessions } from './hooks/useClaude.ts';
import { ListPane } from './list/ListPane.tsx';
import { None } from './list/None.tsx';
import { ClaudeLogin } from './logins/ClaudeLogin.tsx';
import { GithubLogin } from './logins/GithubLogin.tsx';
import type { Account } from './types/claude.ts';

/**
 * What the chat does with Claude on this PC: its projects and their chats, the sessions that run, and the two logins. `rest` is one word
 * (`lib/reach.ts`). The list and what he has chosen from it stand side by side where there is room; elsewhere one hides the other, and the
 * list stays where he left it.
 */
export function ClaudePage({ rest: [place = ''] }: { rest: string[] }) {
  const { unlocked } = useSession();
  const account = useQuery<Account>('claude.account');
  useSessions();                                    // needs the unlock, so that its sheet opens by itself
  if (!unlocked) return <Locked />;
  const at = place.indexOf(':');
  const [kind, what] = at < 0 ? [place, ''] : [place.slice(0, at), place.slice(at + 1)];
  return (
    <Screen title="Claude" fill wide>
      <div className={css.panes} data-open={kind ? true : undefined}>
        <div className={css.pane}><ListPane place={place} account={account} /></div>
        <div className={css.pane}>
          {kind === 'project' && <ProjectView key={place} name={what} />}
          {kind === 'session' && <SessionView key={place} id={what} />}
          {kind === 'claude' && <ClaudeLogin account={account} />}
          {kind === 'github' && <GithubLogin account={account} />}
          {!kind && <Empty text="Choose a project to start Claude in it, or a session that runs." />}
        </div>
      </div>
    </Screen>
  );
}

function Locked() {
  const pc = usePc();
  const link = useLink();
  return (
    <Screen title="Claude">
      <Section title="Running">
        <Empty text="Unlock to see your projects and sessions."
          action={<Button kind="primary" onClick={() => { if (link) void requestUnlock(link); }}>Unlock {pc.name}</Button>} />
      </Section>
      {['Projects', 'Logins'].map((title) => <Section key={title} title={title}><None text="Locked" /></Section>)}
    </Screen>
  );
}
