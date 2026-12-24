/** What a test of this area needs of Node; `@types/node` would put all of Node's globals into the page's types. */
declare module 'node:crypto' {
  export function createHash(name: 'sha256'): { update(data: Uint8Array): { digest(): Uint8Array } };
}
declare module 'node:fs' {
  export function readFileSync(path: string, encoding: 'utf8'): string;
}
