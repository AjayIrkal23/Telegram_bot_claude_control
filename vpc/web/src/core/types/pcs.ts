/** Topic `pcs` of the PC whose page is open (contracts 27.6) and what `vpc.bot.check` answers. */

export type BotState = 'ok' | 'token' | 'foreign' | 'webhook' | 'none';

export type PeerRow = {
  name: string; host: string; root_pub: string; shared: boolean; system?: string;
  since: number | null; online: boolean; away: boolean; heard: number | null;
  /** Whether that PC accepts this page: `mine`, `theirs` (it accepts its own), `none`. */
  page: 'mine' | 'theirs' | 'none';
  claims_alone: boolean;
  /** Which of the two speaks an older version of the link. */
  outdated: 'this' | 'that' | null;
  build?: string;
  bot: { id: number | null; username: string | null; state: BotState } | null;
  old_token: boolean;
  others: string[];
};

export type PcsTopic = {
  me: { name: string; host: string; shared: boolean; system?: string; build: string };
  /** The host of the PC whose page lists all. */
  listing: string;
  peers: PeerRow[];
  invite: { until: number } | null;
  joining: { name: string; until: number; tries?: boolean; error?: string } | null;
  /** The PC that listed the others, taken off the list of this one: they have to be joined again (27.1). */
  lost?: string;
  bot: { id: number | null; username: string | null; state: BotState; webhook?: string; names: string[]; old: string[] };
  installer: { path: string; size: number; sha256: string } | null;
};

export type BotCheck = { id: number; username: string; name: string; webhook: string | null; same: boolean; started: boolean };
