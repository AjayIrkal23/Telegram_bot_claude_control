import type { ClaudeLogin, GithubLogin } from '../types/claude.ts';
import { store } from './reach.ts';

/**
 * The logins that he has begun, for each PC. They stand outside of the pages, so that nothing is lost when he looks at another page in
 * between. A reload keeps the step and the address of a Claude login, in this tab alone. The link and every code stay in memory.
 */
const claude = store<Record<string, ClaudeLogin | null>>({});
const github = store<Record<string, GithubLogin | null>>({});
const asked = store<Record<string, boolean>>({});

const place = (pc: string) => `vpc-claude-login:${pc}`;

function read(pc: string): ClaudeLogin | null {
  try {
    const { step, email } = JSON.parse(sessionStorage.getItem(place(pc)) ?? '{}');
    if (typeof email !== 'string') return null;
    return step === 'code' ? { step, email, url: null } : step === 'email' ? { step, email } : null;
  } catch { return null; }
}

/** Where it stands now. An answer of the PC that comes late asks this: he may have cancelled meanwhile. */
export function claudeLoginNow(pc: string): ClaudeLogin | null {
  const all = claude.get();
  return pc in all ? all[pc] : read(pc);
}

export function setClaudeLogin(pc: string, login: ClaudeLogin | null): void {
  claude.set((old) => ({ ...old, [pc]: login }));
  try {
    if (login && login.step !== 'over') sessionStorage.setItem(place(pc), JSON.stringify({ step: login.step, email: login.email }));
    else sessionStorage.removeItem(place(pc));
  } catch { /* it holds until he reloads */ }
}
export function useClaudeLogin(pc: string): ClaudeLogin | null {
  claude.use();
  return claudeLoginNow(pc);
}

export const setGithubLogin = (pc: string, login: GithubLogin | null): void => github.set((old) => ({ ...old, [pc]: login }));
export const useGithubLogin = (pc: string): GithubLogin | null => github.use()[pc] ?? null;
/** One that went well has been said: from then on the PC says who it is, and that may be somebody else tomorrow. */
export function forgetGithubDone(pc: string): void {
  const login = github.get()[pc];
  if (login?.step === 'over' && login.answer.state === 'ok') setGithubLogin(pc, null);
}
/** The PC is making a code: a second login would replace the first. */
export const setGithubAsked = (pc: string, on: boolean): void => asked.set((old) => ({ ...old, [pc]: on }));
export const useGithubAsked = (pc: string): boolean => asked.use()[pc] ?? false;

/** For the tests: as after a reload of the page. */
export function forgetLogins(): void {
  claude.set({});
  github.set({});
  asked.set({});
}

/** The forms that the PC checks again (`account.py`): a wrong one is said at once, without a way to the PC. */
export const isEmail = (text: string): boolean => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(text);
export const isCode = (text: string): boolean => /^(?=.{20,1024}$)[A-Za-z0-9._~-]+#[A-Za-z0-9._~#-]+$/.test(text);
