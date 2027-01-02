/**
 * An answer `ok: false` (codes: contracts 5.5). The app adds two of its own: `offline`, when the connection ended before the
 * answer came, and `cancelled`, when he said no to a question or closed the PIN sheet. Nothing has to be shown for that one.
 */
export class VpcError extends Error {
  code: string;
  msg: string;
  extra: Record<string, any>;

  constructor(code: string, msg: string, extra: Record<string, any> = {}) {
    super(msg);
    this.name = 'VpcError';
    this.code = code;
    this.msg = msg;
    this.extra = extra;
  }
}

/** Trouble of the PC itself. It ends a login with the same message as a no to this device, but the next try may go well. */
const TROUBLE = new Set(['failed', 'timeout', 'busy', 'bad_args']);

export const isRefusal = ({ code, extra }: VpcError): boolean => Boolean(extra.refused) && !TROUBLE.has(code);

export const cancelled = () => new VpcError('cancelled', '');
export const asVpcError = (error: unknown): VpcError =>
  error instanceof VpcError ? error : new VpcError('failed', error instanceof Error ? error.message : String(error));
