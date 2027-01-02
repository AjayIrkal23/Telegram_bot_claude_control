// Telegram's side of its own script, put into the page before it: the same as in the pictures' stage (scripts/telegramStage.mjs),
// which draws the popup too and keeps one fingerprint token over a reload, as a phone would.
export { telegram as telegramClient } from '../scripts/telegramStage.mjs';
