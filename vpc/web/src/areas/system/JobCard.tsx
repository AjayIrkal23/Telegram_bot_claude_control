import { Meter, Row, Section, useAct, type Job } from '../../core/index.ts';
import css from './system.module.css';

/**
 * The package job that runs, with apt's lines; it is found again after the page was closed. A snap that snapd refused for
 * wanting full access is offered again that way.
 */
export function JobCard({ job }: { job: Job }) {
  const act = useAct();
  const classic = job.state === 'failed' && job.kind === 'pkg.snap.install' && /classic/i.test(job.line);
  const name = job.title.split(' ').at(-1)!;          // "Install <name>"
  return (
    <Section title={job.title}>
      <p className={css.command}>{job.line || 'Starting…'}</p>
      {job.state === 'running' && job.progress !== null && <div className={css.pad}><Meter value={job.progress * 100} label={job.title} /></div>}
      {job.state === 'running' && <Row title="It runs on, also when the app is closed." />}
      {classic && (
        <Row title={`${name} asks for full access to the PC`} onClick={() => act('pkg.snap.install', { name, classic: true }, { vars: { name } })} />
      )}
    </Section>
  );
}
