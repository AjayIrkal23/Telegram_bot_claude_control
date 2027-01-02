// The qa build compiles JSX for development, so that each element comes with its file, line and column; React itself stays the
// built one. Every `on…` is wrapped once and writes down that it ran.
import { Fragment, jsx, jsxs } from 'react/jsx-runtime';
import { at, qa } from './marks.js';

export { Fragment };

export function jsxDEV(type, props, key, isStatic, source) {
  const where = source ? `${source.fileName}:${source.lineNumber}:${source.columnNumber}` : null;
  let given = props;
  if (where) {
    qa.seen.add(where);
    for (const name in props) {
      if (/^on[A-Z]/.test(name) && typeof props[name] === 'function') {
        if (given === props) given = { ...props };
        given[name] = at(props[name], `${where}:${name}`);
      }
    }
  }
  const element = (isStatic ? jsxs : jsx)(type, given, key);
  if (where && typeof type === 'string') qa.made.set(element.props, where);
  return element;
}
