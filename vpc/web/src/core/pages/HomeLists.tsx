import type { CSSProperties, ReactNode } from 'react';
import { formatTime, formatWhen } from '../lib/format.ts';
import { getLinks } from '../state/app.ts';
import { useAllStates } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import type { Facts, Need } from '../types/home.ts';
import type { Pc } from '../types/pc.ts';
import { auditText } from './auditText.ts';
import { figuresOf } from './Figures.tsx';
import css from './homeLists.module.css';
import figures from './load.module.css';

type All = { pc: Pc; facts: Facts }[];

const MOST = 8;
const PAGE_JOB = /\.(search|du)$/;

const List = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className={css.list} aria-label={title}><h2>{title}</h2><ul>{children}</ul></section>
);

/** What waits for him on any PC. `brief`: beside the figures of each PC its name is enough. `more`: what is about all of them. */
export function Needs({ all, brief, more = [] }: { all: All; brief: boolean; more?: Need[] }) {
  const needs = [...more, ...all.flatMap(({ facts }) => facts.needs)].sort((a, b) => Number(b.warn) - Number(a.warn));
  if (!needs.length) return null;
  return (
    <List title="Needs you">
      {needs.map((need) => (
        <li key={`${need.pc}${need.text}${need.note}`}>
          <button type="button" title={`${need.text}: ${need.note}`} onClick={() => go(need.path)}>
            <b data-warn={need.warn || undefined}>{need.text}</b><span className={css.about}>{brief && !more.includes(need) ? need.pc : need.note}</span>
          </button>
        </li>
      ))}
    </List>
  );
}

/** The three figures of every PC: of one or two side by side, each column under the picture of its PC, else a row for each. `cards`: how many pictures there are. */
export function Load({ all, cards }: { all: All; cards: number }) {
  const shown = all.filter(({ facts }) => facts.live);
  if (!shown.length) return null;
  const tables = shown.map(({ pc, facts }) => ({ pc, old: facts.stale, at: facts.at, rows: figuresOf(facts).filter(({ label }) => ['CPU', 'Memory', 'Network'].includes(label)) }));
  // Columns for any number of PCs would lie over each other on a phone.
  if (all.length > 2) return <LoadRows tables={tables} />;
  return (
    <table className={figures.load} data-first={(cards > 1 && shown.length === 1 && shown[0] === all[0]) || undefined} style={{ '--pcs': tables.length } as CSSProperties}>
      <thead><tr><th scope="col"><span className="vh">Figure</span></th>{tables.map(({ pc, old, at }, i) => (
        <th key={pc.name} scope="col">{i === 0 && <span aria-hidden="true">Load</span>}{pc.name}{old && at !== null && ` at ${formatTime(at / 1000)}`}</th>
      ))}</tr></thead>
      <tbody>
        {tables[0].rows.map(({ label }, row) => (
          <tr key={label}>
            <th scope="row"><span className="vh">{label}</span></th>
            {tables.map(({ pc, old, rows }, i) => (
              <td key={pc.name} data-old={old || undefined}><button type="button" onClick={() => go([pc.name, ...rows[row].path])}>{i === 0 && <span aria-hidden="true">{label}</span>}<i>{rows[row].value}</i></button></td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

type LoadTable = { pc: Pc; old: boolean; at: number | null; rows: ReturnType<typeof figuresOf> };

function LoadRows({ tables }: { tables: LoadTable[] }) {
  return (
    <table className={figures.many}>
      <thead><tr><th scope="col">Load</th>{tables[0].rows.map(({ label }) => <th key={label} scope="col">{label}</th>)}</tr></thead>
      <tbody>
        {tables.map(({ pc, old, at, rows }) => (
          <tr key={pc.name}>
            <th scope="row">{pc.name}{old && at !== null && ` at ${formatTime(at / 1000)}`}</th>
            {rows.map(({ label, value, path }) => <td key={label} data-old={old || undefined}><button type="button" onClick={() => go([pc.name, ...path])}><i>{value}</i></button></td>)}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function Terminals({ all }: { all: All }) {
  const open = all.flatMap(({ facts }) => facts.terminals);
  if (!open.length) return null;
  return (
    <List title="Terminals">
      {open.slice(0, MOST).map(({ pc, id, title, root, folder, says }) => (
        <li key={`${pc}${id}`}>
          <button type="button" title={`${title}: ${pc} ${folder}`} onClick={() => go([pc, 'terminal', id])}>
            <span className={css.what}><b>{title}</b><span>{root && <em>root</em>}<code>{pc}</code><code>{folder}</code></span></span><span>{says}</span>
          </button>
        </li>
      ))}
    </List>
  );
}

/** What the PCs work on now. */
export function Running() {
  const states = useAllStates();
  const jobs = getLinks().flatMap(({ pc }) => (states.get(pc.name)?.jobs ?? []).filter(({ kind }) => !PAGE_JOB.test(kind)).map((job) => ({ pc, job })));
  if (!jobs.length) return null;
  return (
    <List title="Running">
      {jobs.map(({ pc, job }) => (
        <li key={`${pc.name}${job.id}`} className={css.job}>
          <button type="button" onClick={() => go([pc.name, 'settings', 'activity'])}>
            <span><b>{job.title} on {pc.name}</b>{job.progress !== null && <span>{Math.round(job.progress * 100)} %</span>}</span>
            {job.progress !== null && <i style={{ '--done': `${job.progress * 100}%` } as CSSProperties} />}
          </button>
        </li>
      ))}
    </List>
  );
}

/** What was done last, on every PC. A locked one does not say it. */
export function Lately({ all }: { all: All }) {
  const states = useAllStates();
  const rows = all.flatMap(({ pc, facts }) => facts.log.map((row) => ({ pc, row }))).sort((a, b) => b.row.ts - a.row.ts).slice(0, MOST);
  const shut = getLinks().filter(({ pc }) => { const { state, unlocked } = states.get(pc.name)!; return !unlocked && (state === 'ready' || state === 'locked'); });
  if (!rows.length && !shut.length) return null;
  return (
    <List title="Activity">
      {shut.map(({ pc }) => <li key={pc.name}><p><span>{pc.name}</span><span>Locked</span></p></li>)}
      {rows.map(({ pc, row }) => {
        const { title, what } = auditText(row, states.get(pc.name)!.actions);
        return (
          <li key={`${pc.name}${row.seq}`}>
            <button type="button" title={[title, what, pc.name].filter(Boolean).join(' · ')} onClick={() => go([pc.name, 'settings', 'activity'])}><span>{title}</span>{all.length > 1 && <small>{pc.name}</small>}<time>{formatWhen(row.ts)}</time></button>
          </li>
        );
      })}
    </List>
  );
}
