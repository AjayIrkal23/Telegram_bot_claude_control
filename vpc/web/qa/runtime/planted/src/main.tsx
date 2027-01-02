// A small app with what press.test.mjs has to find: a control that works, one that does nothing, one that no scene shows, a key
// that the window listens for, a handler that is set by hand, four buttons of one component, as a kit's, and one that loads the
// page anew.
import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';

/** Hands the caller's handler on inside one of its own, so that the element of all four says only this line. */
function Kit({ onClick, children }: { onClick: () => void; children: string }) {
  return <button type="button" onClick={() => onClick()}>{children}</button>;
}

function App() {
  const [said, say] = useState(() => (sessionStorage.getItem('again') ? 'loaded again' : ''));
  const [shown] = useState(false);
  const byHand = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const keys = (event: KeyboardEvent) => { if (event.key === '?') say('help'); };
    window.addEventListener('keydown', keys);
    byHand.current!.onclick = () => say('by hand');
    return () => window.removeEventListener('keydown', keys);
  }, []);
  return (
    <main style={{ font: '16px sans-serif', padding: 16 }}>
      <p>{said}</p>
      <button type="button" onClick={() => say('saved')}>Save</button>
      <button type="button" onClick={() => {}}>Nothing</button>
      <button type="button" ref={byHand}>By hand</button>
      <button type="button" onClick={() => { sessionStorage.setItem('again', '1'); location.reload(); }}>Load again</button>
      {shown && <button type="button" onClick={() => say('secret')}>Secret</button>}
      <div>
        <Kit onClick={() => say('one')}>One</Kit>
        <Kit onClick={() => say('two')}>Two</Kit>
        <Kit onClick={() => say('three')}>Three</Kit>
        <Kit onClick={() => say('four')}>Four</Kit>
      </div>
    </main>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
