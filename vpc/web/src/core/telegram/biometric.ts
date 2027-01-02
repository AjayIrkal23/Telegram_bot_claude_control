import { getConfig, getLinks } from '../state/app.ts';
import { at, isPhone, tg } from './telegram.ts';

/**
 * The fingerprint of a phone (contracts 7). Telegram keeps one value per bot, so it holds the tokens of all PCs as JSON.
 * Whoever changes the entry of one PC reads the value first and writes the whole back.
 */
type Tokens = Record<string, string>;

const manager = () => tg!.BiometricManager;

/** Only on the first PC's page: a page that another PC delivers must never read the first one's token. */
export const mayUseFingerprint = (): boolean => isPhone && at('7.2') && getConfig().pc === getConfig().pcs[0]?.name;

/** `init` calls back only the first time, and perhaps only one of those who ask meanwhile: they all wait for the same start. */
let starting: Promise<void> | null = null;

/** Whether this phone has a fingerprint or a face to offer. */
export async function fingerprintReady(): Promise<boolean> {
  if (!mayUseFingerprint()) return false;
  if (!manager().isInited) {
    starting ??= new Promise<void>((resolve) => { manager().init(() => resolve()); }).finally(() => { starting = null; });
    await starting;
  }
  return manager().isBiometricAvailable;
}

export const fingerprintSaved = async (): Promise<boolean> =>
  (await fingerprintReady()) && manager().isAccessGranted && manager().isBiometricTokenSaved;

export const fingerprintName = (): string => (mayUseFingerprint() && manager().biometricType === 'face' ? 'face' : 'fingerprint');

function readTokens(reason: string): Promise<Tokens | null> {
  if (!manager().isBiometricTokenSaved) return Promise.resolve({});
  return new Promise((resolve) => manager().authenticate({ reason }, (ok, token) => {
    if (!ok) { resolve(null); return; }
    try {
      const found = JSON.parse(token || '{}') as unknown;
      resolve(found && typeof found === 'object' ? found as Tokens : {});
    } catch {
      resolve({});
    }
  }));
}

const writeTokens = (tokens: Tokens): Promise<boolean> =>
  new Promise((resolve) => manager().updateBiometricToken(Object.keys(tokens).length ? JSON.stringify(tokens) : '', resolve));

export type Fingerprint = { token: string; replace: (next: string | null) => Promise<boolean> };

/** Asks for the finger. Null: refused, or no token of this PC. `replace` writes the next token of this PC, or takes the entry out. */
export async function readFingerprint(pc: string, reason: string): Promise<Fingerprint | null> {
  if (!await fingerprintSaved()) return null;
  const tokens = await readTokens(reason);
  if (!tokens?.[pc]) return null;
  return {
    token: tokens[pc],
    replace: (next) => {
      const { [pc]: _old, ...others } = tokens;
      return writeTokens(next ? { ...others, [pc]: next } : others);
    },
  };
}

/** Puts the first token of a PC beside those of the others. */
export async function saveFingerprint(pc: string, token: string): Promise<boolean> {
  if (!await fingerprintReady()) return false;
  if (!manager().isAccessGranted) {
    const what = getLinks().length === 1 ? getLinks()[0].pc.name : 'your PCs';
    const granted = await new Promise<boolean>((resolve) => manager().requestAccess({ reason: `Unlock ${what} without typing the PIN` }, resolve));
    if (!granted) return false;
  }
  const tokens = await readTokens('Add this PC to your fingerprint');
  return tokens ? writeTokens({ ...tokens, [pc]: token }) : false;
}

export async function dropFingerprint(pc: string): Promise<void> {
  if (!await fingerprintSaved()) return;
  const tokens = await readTokens('Take this PC off your fingerprint');
  if (!tokens) return;
  const { [pc]: _old, ...others } = tokens;
  await writeTokens(others);
}
