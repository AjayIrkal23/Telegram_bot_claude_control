import { Component, type ReactNode } from 'react';
import { Button } from '../kit/Button.tsx';
import { Empty } from '../kit/States.tsx';

/** A fault in one page stays in that page: the bars, the other pages and a change that waits for Keep go on working. */
export class Boundary extends Component<{ children: ReactNode }, { broken: boolean }> {
  state = { broken: false };

  static getDerivedStateFromError() {
    return { broken: true };
  }

  render() {
    if (!this.state.broken) return this.props.children;
    return <Empty text="This page stopped because of a fault in the app." action={<Button kind="primary" onClick={() => this.setState({ broken: false })}>Open it again</Button>} />;
  }
}
