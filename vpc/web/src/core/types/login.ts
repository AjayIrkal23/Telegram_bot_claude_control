/** The answer of `vpc.login.get` (contracts 10.3): the web login as this PC keeps it. */
export type LoginState = {
  set: boolean; user: string; since: number | null;
  /** What gives a new browser its first control (25.4). */
  control: 'phone' | 'pin';
  /** "Not me" has shut it until a new password. */
  hold: boolean;
  /** The public key of its passes, "" without one. */
  key: string;
  /** The hosts of the PCs that get passes. */
  shows: string[];
  trusts: string | null;
  off: boolean;
  /** Seconds: until when new places get nothing, after too many tries; null: not closed. */
  closed_until: number | null;
  /** On a shared PC that belongs with a PC of his alone: that one's name. There is no web login on this one then. */
  belongs_to: string | null;
};
