import { IconPrinter } from '@tabler/icons-react';
import { Empty, Row, Section, Sheet, toast, useAct, usePc, type VpcError } from '../../../core/index.ts';
import { Unread } from '../../overview/Unread.tsx';
import { useAsked } from '../../overview/useAsked.ts';
import { brief, one } from '../lib/refs.ts';
import type { Item } from '../types/files.ts';

type Printer = { name: string; state: string; reason: string; default: boolean };
/** As the page of the printers says them. */
const STATE: Record<string, string> = { idle: 'Ready', printing: 'Printing', stopped: 'Stopped' };

export function PrintSheet({ item, onClose }: { item: Item; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const { data, error, again } = useAsked<{ rows: Printer[] }>('printers');
  const print = async (printer: string) => {
    try {
      // Quiet, because what follows says more than the "Done." that would stand above it.
      await act('print.file', { printer, ...one('path', item.ref) }, { quiet: true });
    } catch (failed) {
      const { code, msg } = failed as VpcError;
      if (code !== 'locked') toast(msg || `${pc.name} could not print it.`, 'warn', pc.name);          // locked: the files give way to the unlock
      return;
    }
    toast(`${item.name} is with ${printer}.`, 'info', pc.name);
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title={`Print ${brief(item.name)}`} pc={pc.name}>
      {!data ? <Unread error={error} again={again} count={2} /> : !data.rows.length ? <Empty icon={IconPrinter} text={`${pc.name} has no printer.`} /> : (
        <Section>
          {[...data.rows].sort((a, b) => Number(b.default) - Number(a.default)).map(({ name, state, reason }) => (
            <Row key={name} icon={IconPrinter} title={name} note={[STATE[state] ?? state, reason].filter((word) => word && word !== 'none').join(' · ')} onClick={() => print(name)} />
          ))}
        </Section>
      )}
    </Sheet>
  );
}
