import { Component, useEffect, type ReactNode } from 'react';
import { Button } from '../kit/Button.tsx';
import { Empty } from '../kit/States.tsx';
import { updateNow } from '../pwa/NewVersion.tsx';
import { getLinks } from '../state/app.ts';
import { toast } from '../state/overlays.ts';
import { checkBuild, GONE, newBuild, saying } from './newBuild.ts';
import css from './shell.module.css';

/** The file of a page did not come; Chrome, Firefox and Safari in their own words. */
const NOT_LOADED = /dynamically imported module|importing a module script failed/i;

/** `lazy` keeps a failed load for good, so only a new start of the app helps. Without a connection that would leave an empty window. */
async function startAgain(how: () => void): Promise<void> {
  const answers = await fetch('/config.json', { cache: 'no-store' }).then(({ ok }) => ok, () => false);
  if (answers) how(); else toast('There is no connection just now.', 'warn');
}

/** After an update the file is gone for good, and the sentence says that; `updateNow` asks first when something is held. */
function NotLoaded() {
  const newer = newBuild.use() !== null;
  useEffect(() => {
    saying.pages++;
    void checkBuild();
    return () => { saying.pages--; };
  }, []);
  const again = newer ? () => { void updateNow(); } : () => window.location.reload();
  return <Empty text={newer ? GONE : 'This page could not be loaded.'}
    action={<Button kind="primary" onClick={() => { void startAgain(again); }}>{newer ? 'Load it again' : 'Load the app again'}</Button>} />;
}

type Fault = 'page' | 'load' | null;

/** A fault in one page stays in that page: the bars, the other pages and a change that waits for Keep go on working. */
export class Boundary extends Component<{ children: ReactNode }, { fault: Fault }> {
  state = { fault: null as Fault };

  static getDerivedStateFromError(error: unknown): { fault: Fault } {
    return { fault: NOT_LOADED.test(String(error)) ? 'load' : 'page' };
  }

  #opened = false;

  /** With the value that stopped the page, which is kept for a page that he comes back to, it would stop for ever. */
  #open = () => {
    this.#opened = true;
    getLinks().forEach((link) => link.readAnew());
    this.setState({ fault: null });
  };

  componentDidCatch() {
    if (this.#opened && this.state.fault === 'page') toast('This page stopped again.', 'warn');
  }

  render() {
    const { fault } = this.state;
    if (!fault) return this.props.children;
    return (
      <div className={css.alone}>
        {fault === 'load' ? <NotLoaded /> : <Empty text="This page stopped because of a fault in the app." action={<Button kind="primary" onClick={this.#open}>Open it again</Button>} />}
      </div>
    );
  }
}
