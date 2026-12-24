import { Screen } from '../../core/index.ts';
import { FreshRows } from './FreshRows.tsx';

/** A page that is nothing but the rows of a panel. */
export const rowsPage = (title: string, panel: string, ids?: string[]) => function RowsPage() {
  return <Screen title={title}><FreshRows panel={panel} ids={ids} /></Screen>;
};

export const CLOCK = ['ntp', 'time', 'timezone', 'autotz', 'clock24', 'weekday', 'date', 'seconds', 'weekstart', 'weeknumbers'];
export const LANGUAGE = ['language', 'formats'];
