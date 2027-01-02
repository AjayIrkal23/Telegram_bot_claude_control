// What a press alone does not reach on Claude and the logins: a control that only one scene brings, when the run has pressed its
// look-alike elsewhere, and "Try again", which stands there only after 10 s without an answer.
// A step brings the page to the point where the control stands: the run presses it itself. "Try again" is pressed by the step: the kit
// puts its own function on that button, so the run cannot tell that the caller's function is behind it.
const A = 'src/areas/claude';

/** After 10 s without an answer the grey rows give way to "Try again". `within`: where more than one block waits for the PC. */
const retry = async (page, within = page) => {
  const button = within.getByRole('button', { name: 'Try again' }).first();
  await button.waitFor({ timeout: 13_000 });
  await button.click();
};
const on = (scene, work = async () => {}) => Object.assign((page, world) => work(page, world), { scene });
const later = (scene) => on(scene, (page) => retry(page));

export const steps = {
  // Two buttons say "Unlock mercy": the one of the header is the core's. The sheet of the lock is closed first.
  [`${A}/ClaudePage.tsx#Locked/Button.onClick[0]`]: on('list-locked-offline'),
  [`${A}/ClaudePage.tsx#Locked/Button.onClick[1]`]: on('list-locked', async (page) => {
    await page.getByRole('button', { name: 'Close' }).first().click({ timeout: 3000 }).catch(() => {});
  }),
  [`${A}/detail/ProjectView.tsx#ProjectView/Button.onClick[0]`]: on('project-failed'),
  [`${A}/detail/ProjectView.tsx#ProjectView/Button.onClick[2]`]: on('project-failed'),
  [`${A}/detail/ProjectView.tsx#ProjectView/Running.onLook[0]`]: on('project-no-link'),
  ['src/areas/overview/Unread.tsx#Unread/Loading.onRetry[0]']: later('project-loading'),
  [`${A}/detail/Running.tsx#Running/Button.onClick[0]`]: on('session'),
  [`${A}/detail/Running.tsx#Running/Button.onClick[1]`]: on('project-no-link'),
  [`${A}/detail/Running.tsx#Running/Button.onClick[3]`]: on('session-ended'),
  [`${A}/list/ListPane.tsx#Logins/ErrorState.onRetry[0]`]: on('list-error'),
  // Above the projects waits the list of the running sessions, whose "Try again" has no function of this area behind it.
  [`${A}/list/ProjectList.tsx#ProjectList/Loading.onRetry[0]`]: on('list-loading', (page) => retry(page, page.getByRole('region', { name: 'Projects' }))),
  [`${A}/logins/ClaudeLogin.tsx#ClaudeLogin/ErrorState.onRetry[0]`]: on('claude-error'),
  [`${A}/logins/ClaudeLogin.tsx#ClaudeLogin/Loading.onRetry[0]`]: later('claude-loading'),
  [`${A}/logins/GithubLogin.tsx#GithubLogin/ErrorState.onRetry[0]`]: on('github-error'),
  [`${A}/logins/GithubLogin.tsx#GithubLogin/Loading.onRetry[0]`]: later('github-loading'),
  [`${A}/logins/Over.tsx#Over/Button.onClick[2]`]: on('claude-failed'),
};
