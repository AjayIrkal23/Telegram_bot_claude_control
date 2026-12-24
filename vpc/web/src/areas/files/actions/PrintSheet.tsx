import { IconPrinter } from '@tabler/icons-react';
import { Empty, ErrorState, Loading, Row, Section, Sheet, toast, useAct, usePc, useTopic } from '../../../core/index.ts';
import { brief, one } from '../lib/refs.ts';
import type { Item } from '../types/files.ts';

type Printer = { name: string; state: string; reason: string; default: boolean };

export function PrintSheet({ item, onClose }: { item: Item; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const { data, error } = useTopic<{ rows: Printer[] }>('printers');
  const print = async (printer: string) => { await act('print.file', { printer, ...one('path', item.ref) }); toast(`${item.name} is with ${printer}.`); onClose(); };
  return (
    <Sheet open onClose={onClose} title={`Print ${brief(item.name)}`} pc={pc.name}>
      {!data ? (error ? <ErrorState error={error} /> : <Loading count={2} />) : !data.rows.length ? <Empty icon={IconPrinter} text={`${pc.name} has no printer.`} /> : (
        <Section>
          {[...data.rows].sort((a, b) => Number(b.default) - Number(a.default)).map(({ name, state, reason }) => (
            <Row key={name} icon={IconPrinter} title={name} note={[state, reason].filter((word) => word && word !== 'none').join(' · ')} onClick={() => print(name)} />
          ))}
        </Section>
      )}
    </Sheet>
  );
}
