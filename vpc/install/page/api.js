// The requests of contracts 28.5. Every answer is signed with the half of the key after `#` that no cookie holds, so
// another program that took the port gets nothing: before a secret leaves, a fresh answer has to carry the right proof.
const STORE = 'setup-proof';
const encoder = new TextEncoder();
let key = null;

export class Closed extends Error {}

export class Said extends Error {
  constructor(message, code) {
    super(message);
    this.code = code;
  }
}

const bytes = (text) => Uint8Array.from(atob(text.replaceAll('-', '+').replaceAll('_', '/')), (c) => c.charCodeAt(0));
const b64u = (data) => btoa(String.fromCharCode(...data)).replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '');

async function send(method, path, body) {
  let response, text, good;
  try {
    response = await fetch(path, { method, cache: 'no-store', body: method === 'POST' ? JSON.stringify(body) : undefined,
      headers: method === 'POST' ? { 'X-Setup': '1', 'Content-Type': 'application/json' } : {} });
    text = await response.text();
    const proof = response.headers.get('X-Proof');
    good = proof && await crypto.subtle.verify('HMAC', key, bytes(proof), encoder.encode(`${path}\n${text}`));
  } catch {
    throw new Closed();
  }
  if (!good) throw new Closed();
  const answer = JSON.parse(text);
  if (!answer.ok) throw new Said(answer.msg, answer.code);
  return answer.data;
}

// The key is used once and leaves the address line; a page that is loaded again goes on with its cookie.
export async function open() {
  const hash = location.hash.slice(1);
  let openKey;
  if (hash) {
    history.replaceState(null, '', location.pathname);
    let both;
    try {
      both = bytes(hash);
    } catch {
      throw new Closed();
    }
    openKey = b64u(both.slice(0, 16));
    sessionStorage.setItem(STORE, b64u(both.slice(16)));
  }
  const half = sessionStorage.getItem(STORE);
  if (!half) throw new Closed();
  key = await crypto.subtle.importKey('raw', bytes(half), { name: 'HMAC', hash: 'SHA-256' }, false, ['verify']);
  return send('POST', '/api/open', openKey ? { key: openKey } : {});
}

export const get = (name) => send('GET', `/api/${name}`);

export async function post(name, body = {}, secret = false) {
  if (secret) await get('state');
  return send('POST', `/api/${name}`, body);
}
