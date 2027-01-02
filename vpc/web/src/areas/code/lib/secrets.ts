/**
 * A secret by its own shape, as `mask.holds_secret` of the PC knows it: what he has typed since the last saving the PC has not seen, and no draft of it may stay
 * on this device. The same cases check both, `vpc/tests/data/code/secrets.json`.
 */
const BEGINNINGS = ['ghp_', 'gho_', 'ghu_', 'ghs_', 'ghr_', 'github_pat_', 'glpat-', 'sk-', 'xoxa-', 'xoxb-', 'xoxp-', 'xoxr-', 'xoxs-', 'AIza', 'hf_', 'npm_'];
const BOT = /(?:^|[^0-9])[0-9]{6,12}:[A-Za-z0-9_-]{30,}/;

function looksLikeOne(run: string): boolean {
  if (BEGINNINGS.some((beginning) => run.startsWith(beginning)) || (run.startsWith('AKIA') && run.length === 20)) return true;
  if (run.length >= 30 && run.startsWith('eyJ')) return true;
  return run.length >= 32 && /^[A-Za-z0-9]+$/.test(run) && /[A-Z]/.test(run) && /[a-z]/.test(run) && /[0-9]/.test(run);
}

export function holdsSecret(text: string): boolean {
  if (/-----BEGIN[^]{0,47}?KEY/.test(text) || BOT.test(text)) return true;          // within 60 signs, as `mask.holds_secret` reads
  for (const [run] of text.matchAll(/[A-Za-z0-9_.-]{20,}/g)) if (looksLikeOne(run)) return true;
  return false;
}
