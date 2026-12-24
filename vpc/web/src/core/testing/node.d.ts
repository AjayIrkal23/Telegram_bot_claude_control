/** The one thing of Node that a test needs; `@types/node` would put all of Node's globals into the page's types. */
declare module 'node:child_process' {
  export function execFileSync(file: string, args: string[], options: { input?: string; encoding: 'utf8'; cwd?: string }): string;
}
