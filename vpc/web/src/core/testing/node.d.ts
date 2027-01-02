/** The little of Node that tests need; `@types/node` would put all of Node's globals into the page's types. */
declare module 'node:child_process' {
  export function execFileSync(file: string, args: string[], options: { input?: string; encoding: 'utf8'; cwd?: string }): string;

  type Output = { setEncoding(encoding: 'utf8'): void; on(event: 'data', listener: (text: string) => void): void };
  export function spawn(file: string, args: string[]): {
    stdin: { write(text: string): void; end(): void }; stdout: Output; stderr: Output;
    on(event: 'exit' | 'error', listener: () => void): void;
  };
}
