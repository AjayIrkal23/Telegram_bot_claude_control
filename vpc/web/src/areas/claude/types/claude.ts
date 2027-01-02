/** What the PC says about Claude and GitHub (contracts 10.3, 10.4, 21). */
/** `stopping`: somebody stops it, here or in the chat. `since` in seconds. */
export type SessionRow = { key: string; label: string; folder: string; dead: boolean; stopping: boolean; since: number; url: string | null };
/** `tail`: the last lines of its screen, always shown as text. */
export type SessionDetail = SessionRow & { tail: string };
export type SessionTopic = SessionDetail | { gone: true };

export type Chat = { id: string; title: string; mtime: number };
export type Projects = { root: string; names: string[] };
export type Project = { label: string; folder: string; session: SessionDetail | null; chats: Chat[] };

/** The one row of a job `claude.open`: what it was asked for, and at its end what came of it. */
export type OpenRow = {
  name: string; chat: string | null; state: 'starting' | 'running' | 'exited' | 'stopped';
  key?: string; url?: string | null; reused?: boolean; tail?: string;
};

/** `claude` null: nobody. `github` "": nobody that GitHub accepts, null: GitHub did not answer. */
export type Account = { claude: string | null; github: string | null };
export type CodeAnswer = { result: 'ok' | 'failed' | 'pending' | 'gone'; screen: string; at: number; running: number };
export type GithubAnswer = { state: 'ok' | 'failed' | 'pending' | 'gone'; user: string | null; screen: string };

/**
 * Where a Claude login stands. `since` (ms): he waits for the PC, for the sign-in page or for what it says to the code. `url` is lost with a
 * reload of the page: only the step and the address are kept, never a code. `renewing`: a new sign-in page is on its way, with which the PC ends
 * the login of the one before.
 */
export type ClaudeLogin =
  | { step: 'email'; email: string; since?: number; failed?: { msg: string; screen: string } }
  | { step: 'code'; email: string; url: string | null; since?: number; renewing?: boolean }
  | { step: 'over'; email: string; answer: CodeAnswer };
/** `until` in ms: GitHub takes a code for 15 minutes. */
export type GithubLogin = { step: 'code'; code: string; url: string; until: number } | { step: 'over'; answer: GithubAnswer };
