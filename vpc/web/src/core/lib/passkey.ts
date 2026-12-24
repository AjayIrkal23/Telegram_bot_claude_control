import { b64u, unb64u } from './bytes.ts';
import { APP_NAME } from '../name.ts';
import type { PasskeyAnswer, PasskeyOptions } from '../types/wire.ts';

/** Passkeys of the browser door (contracts 7): fingerprint, face or device PIN, checked by the device itself. */
export const passkeysWork = (): boolean => typeof window.PublicKeyCredential === 'function' && Boolean(navigator.credentials);

const known = (ids: string[]): PublicKeyCredentialDescriptor[] => (ids ?? []).map((id) => ({ type: 'public-key', id: unb64u(id) }));

export async function askPasskey(options: PasskeyOptions): Promise<PasskeyAnswer> {
  const credential = await navigator.credentials.get({
    publicKey: {
      challenge: unb64u(options.challenge), rpId: options.rp_id, allowCredentials: known(options.allow),
      userVerification: 'required', timeout: 120_000,
    },
  }) as PublicKeyCredential;
  const response = credential.response as AuthenticatorAssertionResponse;
  return {
    id: b64u(credential.rawId), client_data: b64u(response.clientDataJSON), auth_data: b64u(response.authenticatorData),
    signature: b64u(response.signature),
  };
}

export async function makePasskey(options: PasskeyOptions, pc: string): Promise<Record<string, unknown>> {
  const credential = await navigator.credentials.create({
    publicKey: {
      challenge: unb64u(options.challenge), rp: { id: options.rp_id, name: APP_NAME },
      user: { id: unb64u(options.user_id), name: options.user_name, displayName: pc },
      pubKeyCredParams: [{ type: 'public-key', alg: -7 }, { type: 'public-key', alg: -257 }],
      authenticatorSelection: { userVerification: 'required', residentKey: 'preferred' },
      excludeCredentials: known(options.exclude), attestation: 'none', timeout: 120_000,
    },
  }) as PublicKeyCredential;
  const response = credential.response as AuthenticatorAttestationResponse;
  return {
    cred_id: b64u(credential.rawId), spki: b64u(response.getPublicKey()!), alg: response.getPublicKeyAlgorithm(),
    client_data: b64u(response.clientDataJSON), auth_data: b64u(response.getAuthenticatorData()),
  };
}
