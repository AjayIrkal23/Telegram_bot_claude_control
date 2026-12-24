import { useEffect, useRef } from 'react';
import uPlot from 'uplot';
import 'uplot/dist/uPlot.min.css';
import css from './overview.module.css';

const SPAN = 60;
const XS = Array.from({ length: SPAN }, (_, i) => i - SPAN + 1);

/** The colour of a token where the chart stands, read at every drawing, so that a new theme reaches it. */
const token = (element: Element, name: string) => () => getComputedStyle(element).getPropertyValue(name).trim();

const padded = (values: number[]) => [...Array<null>(SPAN - values.length).fill(null), ...values];

/** The last minute of one figure in per cent: no animation, one `setData` for each new value; a finger or pointer reads it. */
export function Chart({ values, label }: { values: number[]; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const plot = useRef<uPlot | null>(null);
  const read = useRef<HTMLSpanElement>(null);
  const now = values.at(-1);

  useEffect(() => {
    const element = box.current!;
    const font = getComputedStyle(element);
    const size = () => ({ width: element.clientWidth || 300, height: element.clientHeight || 120 });
    const chart = new uPlot({
      ...size(),
      cursor: { y: false, drag: { x: false, y: false } },
      legend: { show: false },
      scales: { x: { time: false, range: [-SPAN + 1, 0] }, y: { range: [0, 100] } },
      axes: [
        { show: false },
        { stroke: token(element, '--hint'), font: `${font.fontSize} ${font.fontFamily}`, size: 40, ticks: { show: false },
          grid: { stroke: token(element, '--sep'), width: 1 }, splits: () => [0, 50, 100], values: (_, splits) => splits.map(String) },
      ],
      series: [{}, { stroke: token(element, '--line'), width: 2, points: { show: false } }],
      hooks: {
        setCursor: [(u) => {
          const value = u.cursor.idx === null || u.cursor.idx === undefined ? null : u.data[1][u.cursor.idx];
          if (read.current) read.current.textContent = typeof value === 'number' ? `${Math.round(value)} %, ${SPAN - 1 - u.cursor.idx!} s ago` : '';
        }],
      },
    }, [XS, padded([])], element);
    plot.current = chart;
    const watch = new ResizeObserver(() => chart.setSize(size()));
    watch.observe(element);
    return () => { watch.disconnect(); chart.destroy(); plot.current = null; };
  }, []);

  useEffect(() => { plot.current?.setData([XS, padded(values)]); }, [values]);

  return (
    <div>
      <p className={css.figure}>
        <b>{now === undefined ? '—' : `${Math.round(now)} %`}</b>
        <span ref={read}>last minute</span>
      </p>
      <div ref={box} className={css.chart} role="img" aria-label={`${label}, last minute${now === undefined ? '' : `, now ${Math.round(now)} %`}`} />
    </div>
  );
}
