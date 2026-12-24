const ON = 'M13 12H53a36 36 0 0 1 0 72H13a6 6 0 0 1-6-6V18a6 6 0 0 1 6-6zM53 29a19 19 0 1 0 0 38a19 19 0 0 0 0-38z';
const OFF = 'M83 12H43a36 36 0 0 0 0 72h40a6 6 0 0 0 6-6V18a6 6 0 0 0-6-6zM43 29a19 19 0 1 1 0 38a19 19 0 0 1 0-38z';

/** The mark of the app, a switch; `off` where no PC answers. */
export const Logo = ({ size = 20, off }: { size?: number; off?: boolean }) => (
  <svg width={size} height={size} viewBox="0 0 96 96" aria-hidden="true"><path fill="currentColor" fillRule="evenodd" d={off ? OFF : ON} /></svg>
);
