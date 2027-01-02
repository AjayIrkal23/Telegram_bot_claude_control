import { useState } from 'react';
import { Button, Empty, Row, Section, useAct, usePc, useSession } from '../../core/index.ts';
import { DevicePage, useHas } from './common.tsx';
import css from './dev.module.css';
import type { Camera } from './types.ts';

export function CamerasPage() {
  return <DevicePage<{ rows: Camera[] }> title="Cameras" topic="cameras">{(data) => <Inside rows={data.rows} />}</DevicePage>;
}

/** Standard base64 for a data address. */
const picture = (jpeg: string): string => {
  const b64 = jpeg.replaceAll('-', '+').replaceAll('_', '/');
  return `data:image/jpeg;base64,${b64}${'='.repeat((4 - (b64.length % 4)) % 4)}`;
};

/** One picture, shown once and held only while this page is open and the PC is unlocked. */
function Inside({ rows }: { rows: Camera[] }) {
  const act = useAct();
  const has = useHas();
  const pc = usePc();
  const { unlocked } = useSession();
  const [taken, setTaken] = useState<{ id: string; src: string; at: Date } | null>(null);
  if (taken && !unlocked) setTaken(null);
  if (!rows.length) return <Empty text={`${pc.name} has no camera.`} />;
  const take = async (id: string) => {
    const { jpeg } = await act('cam.snapshot', { id });
    setTaken({ id, src: picture(jpeg), at: new Date() });
  };
  return (
    <>
      {rows.map((camera) => (
        <div key={camera.id} className={css.block}>
          <Section title={camera.name}>
            {has('cam.snapshot') && <Row title="One picture" note="Not saved anywhere. The PC notes that it was taken." end={<Button kind="primary" onClick={() => take(camera.id)}>Take a picture</Button>} />}
          </Section>
          {taken?.id === camera.id && (
            <>
              <img className={css.picture} src={taken.src} alt={`${camera.name}, ${taken.at.toLocaleTimeString('en-GB')}`} />
              <p className={css.note}>{`Taken at ${taken.at.toLocaleTimeString('en-GB')}.`}</p>
              <div className={css.buttons}><Button onClick={() => setTaken(null)}>Remove the picture</Button></div>
            </>
          )}
        </div>
      ))}
    </>
  );
}
