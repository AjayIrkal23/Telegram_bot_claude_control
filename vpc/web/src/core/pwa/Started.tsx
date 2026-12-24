import { Component, useEffect, type ReactNode } from 'react';
import { getConfig } from '../state/app.ts';
import css from './pwa.module.css';

/** Sets `data-started` on <html> once the app stands: the installer looks for it and takes a version back that never gets so far. */
function Started() {
  useEffect(() => { document.documentElement.dataset.started = ''; }, []);
  return null;
}

/**
 * Around the whole app (ui-shell.md 10.7). A fault that no page catches shows the same words as the plain text of the HTML files, which
 * stands there while no script runs: a broken version never leaves him with an empty page.
 */
export class Whole extends Component<{ children: ReactNode }, { broken: boolean }> {
  state = { broken: false };

  static getDerivedStateFromError() {
    return { broken: true };
  }

  render() {
    if (!this.state.broken) return <><Started />{this.props.children}</>;
    const others = getConfig().pcs.filter(({ host }) => host !== window.location.host);
    return (
      <div className={css.broken} role="alert">
        <h1>This page does not start.</h1>
        <a href="">Load again</a>
        <p>The chat in Telegram works meanwhile.</p>
        {others.map(({ name, host }) => <p key={name}>{name}: <a href={`https://${host}/`}>{host}</a></p>)}
      </div>
    );
  }
}
