import { Segmented, Sheet, usePc } from '../../../core/index.ts';
import type { Kept } from '../types/view.ts';
import css from './sheets.module.css';

const TRACKPAD = [
  ['Move one finger', 'Moves the pointer'], ['Tap', 'Click'], ['Tap, then hold and move', 'Drag'], ['Hold still', 'Right click'],
  ['Tap with two, three fingers', 'Right, middle click'], ['Move two fingers', 'Scroll'], ['Pinch', 'Larger or smaller'],
];
const TOUCH = [
  ['Tap', 'Click there'], ['Move one finger', 'Scroll'], ['Tap, then hold and move', 'Drag'], ['Hold still', 'Right click'],
  ['Tap with two, three fingers', 'Right, middle click'], ['Move two fingers', 'Moves the view'], ['Pinch', 'Larger or smaller'],
];

/** What the fingers do: a mouse of their own, or the place that they touch. */
export function FingerSheet({ open, onClose, mode, onMode }: { open: boolean; onClose: () => void; mode: Kept['mode']; onMode: (mode: Kept['mode']) => void }) {
  const pc = usePc();
  return (
    <Sheet open={open} onClose={onClose} title="Fingers" pc={pc.name}>
      <Segmented label="What fingers do" value={mode} onChange={onMode} options={[{ v: 'trackpad', label: 'Trackpad' }, { v: 'touch', label: 'Touch' }]} />
      <dl className={css.gestures}>
        {(mode === 'touch' ? TOUCH : TRACKPAD).map(([what, does]) => <div key={what}><dt>{what}</dt><dd>{does}</dd></div>)}
      </dl>
    </Sheet>
  );
}
