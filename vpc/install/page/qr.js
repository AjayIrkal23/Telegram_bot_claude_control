// The server sends a code as rows of dots (contracts 28.5); they are drawn black on white with a light border.
const SVG = 'http://www.w3.org/2000/svg';

const make = (tag, attrs) => {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
};

export function picture(rows, label) {
  const side = rows.length + 8;
  const dots = rows.flatMap((row, y) => [...row].map((dot, x) => (dot === '1' ? `M${x + 4} ${y + 4}h1v1h-1z` : '')));
  const svg = make('svg', { class: 'qr', viewBox: `0 0 ${side} ${side}`, role: 'img', 'aria-label': label,
    'shape-rendering': 'crispEdges' });
  svg.append(make('rect', { width: side, height: side, fill: '#fff' }), make('path', { d: dots.join(''), fill: '#000' }));
  return svg;
}
