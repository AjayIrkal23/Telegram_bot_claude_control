import { useState } from 'react';
import { PcBadge, PcScope } from '../kit/PcBadge.tsx';
import { Segmented } from '../kit/Fields.tsx';
import { getLinks } from '../state/app.ts';
import { useSize } from '../state/size.ts';
import type { AreaDef } from '../types/area.ts';
import type { Pc } from '../types/pc.ts';
import css from './both.module.css';

let kept = false;

/**
 * The overview: this PC, or in a wide window both side by side. In a narrower one the second only goes out of sight: a sheet that
 * he opened there stays when he turns a tablet.
 */
export function Both({ pc, Page, rest }: { pc: Pc; Page: AreaDef['Page']; rest: string[] }) {
  const [both, setBoth] = useState(kept);
  const wide = useSize() === 'wide';
  const others = rest.length ? [] : getLinks().map((link) => link.pc).filter(({ name }) => name !== pc.name);
  return (
    <div className={css.box}>
      {wide && others.length > 0 && (
        <div className={css.bar}>
          <Segmented label="Which PCs" value={both ? 'both' : 'one'} onChange={(value) => { kept = value === 'both'; setBoth(kept); }}
            options={[{ v: 'one', label: pc.name }, { v: 'both', label: 'Both' }]} />
        </div>
      )}
      <div className={css.pages}>
        <div className={css.one}><Page rest={rest} /></div>
        {both && others.map((other) => (
          <PcScope key={other.name} pc={other} className={css.other} style={wide ? undefined : { display: 'none' }}>
            <p><PcBadge size={24} />{other.name}</p>
            <div className={css.one}><Page rest={rest} /></div>
          </PcScope>
        ))}
      </div>
    </div>
  );
}
