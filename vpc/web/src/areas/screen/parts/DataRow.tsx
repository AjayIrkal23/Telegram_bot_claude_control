import { useEffect, useState } from 'react';
import { formatBytes, isPhone, Row } from '../../../core/index.ts';
import { thrift, type Thrift } from '../picture/network.ts';
import type { Stage } from '../stage.ts';
import type { Quality } from '../types/view.ts';

const WHY: Record<NonNullable<Thrift>, string> = {
  saving: ' while data saving is on', mobile: ' on mobile data', unknown: ', because this phone does not say whether it is on Wi-Fi',
};
const mbit = (kbit: number): string => `${kbit / 1000} Mbit/s`;

/** What the live picture has used since he opened it, and the most that it takes now. */
export function DataRow({ stage, quality }: { stage: Stage; quality: Quality }) {
  const [, look] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => look((n) => n + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  const why = quality === 'auto' ? thrift(isPhone) : null;
  return <Row title="Data" value={formatBytes(stage.viewer.bytes)} note={`Up to ${mbit(stage.most)}${why ? `${WHY[why]}. “Sharp text” takes up to ${isPhone ? 4 : 8}.` : ''}`} />;
}
