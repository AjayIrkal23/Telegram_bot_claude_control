// Every place of one source file that he can press or that runs by itself. list.mjs lists them; the qa build wraps those that
// JSX does not carry, under the same ids. A place is file, component, element, property and count: never a line.
import ts from 'typescript';

/** Tests and their helpers draw nothing that he sees. */
export const shown = (file) => /\.tsx?$/.test(file) && !/\.test\.tsx?$|\.d\.ts$|(^|\/)testing(\.tsx?|\/)/.test(file);

const handlerName = /^on[A-Z]/;
const fnLike = (node) => ts.isArrowFunction(node) || ts.isFunctionExpression(node) || ts.isIdentifier(node) || ts.isPropertyAccessExpression(node);

function owner(node) {
  for (let n = node.parent; n; n = n.parent) {
    if (ts.isFunctionDeclaration(n) && n.name) return n.name.text;
    if ((ts.isVariableDeclaration(n) || ts.isPropertyAssignment(n)) && n.initializer && (ts.isArrowFunction(n.initializer) || ts.isFunctionExpression(n.initializer))) return n.name.getText();
  }
  return 'top';
}

/** What he would call it: its label, else its first written words. */
function words(element) {
  for (const attr of element.attributes.properties) {
    if (ts.isJsxAttribute(attr) && /^(aria-label|label|title)$/.test(attr.name.getText()) && attr.initializer && ts.isStringLiteral(attr.initializer)) return attr.initializer.text;
  }
  const whole = element.parent;
  if (ts.isJsxElement(whole)) {
    const text = whole.children.filter(ts.isJsxText).map((child) => child.text.trim()).filter(Boolean).join(' ');
    if (text) return text;
  }
  return '';
}

export function parse(rel, text) {
  const source = ts.createSourceFile(rel, text, ts.ScriptTarget.Latest, true, rel.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
  const sites = [];
  const components = [];
  const counts = new Map();
  const position = (pos) => {
    const { line, character } = source.getLineAndCharacterOfPosition(pos);
    return { pos, line: line + 1, col: character + 1 };
  };
  const add = (node, element, prop, more) => {
    const component = owner(node);
    const stem = `${rel}#${component}/${element}.${prop}`;
    const n = counts.get(stem) ?? 0;
    counts.set(stem, n + 1);
    sites.push({ place: `${stem}[${n}]`, component, element, prop, name: `${element} ${prop}`, ...more });
  };
  const span = (node) => [node.getStart(source), node.getEnd()];

  const visit = (node) => {
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      const tag = node.tagName.getText();
      const label = words(node);
      const loc = position(node.getStart(source));
      for (const attr of node.attributes.properties) {
        if (!ts.isJsxAttribute(attr)) continue;
        const name = attr.name.getText();
        if (handlerName.test(name)) add(node, tag, name, { type: 'jsx', loc, name: label || `${tag} ${name}` });
        if (tag === 'a' && name === 'href') add(node, tag, 'href', { type: 'link', loc, name: label || 'link' });
      }
      if (tag === 'summary') add(node, tag, 'summary', { type: 'link', loc, name: label || 'summary' });
    }
    if (ts.isCallExpression(node)) {
      const called = node.expression;
      const method = ts.isPropertyAccessExpression(called) ? called.name.text : ts.isIdentifier(called) ? called.text : '';
      const [event, fn] = node.arguments;
      if (fn && /^(add|remove)EventListener$/.test(method)) {
        const target = ts.isPropertyAccessExpression(called) ? called.expression.getText() : 'window';
        const said = ts.isStringLiteral(event) ? event.text : event.getText();
        const adds = method === 'addEventListener';
        const more = { type: adds ? 'listen' : 'unlisten', span: span(fn), event: event.getText(), name: `${target} ${said}` };
        if (adds) add(node, target, `on:${said}`, more); else sites.push(more);
      }
    }
    if (ts.isBinaryExpression(node) && node.operatorToken.kind === ts.SyntaxKind.EqualsToken
      && ts.isPropertyAccessExpression(node.left) && /^on[a-z]+$/.test(node.left.name.text) && fnLike(node.right)) {
      add(node, node.left.expression.getText(), node.left.name.text, { type: 'assign', span: span(node.right) });
    }
    if (ts.isObjectLiteralExpression(node)) {
      const named = new Map(node.properties.filter((one) => one.name).map((one) => [one.name.getText(), one]));
      const run = named.get('run');
      const key = named.get('key');
      if (run && key && ts.isPropertyAssignment(run) && ts.isPropertyAssignment(key) && ts.isStringLiteral(key.initializer)) {
        add(node, 'keymap', key.initializer.text, { type: 'key', span: span(run.initializer), name: `key ${key.initializer.text}` });
      }
      // A hook hands its handlers out as an object; JSX spreads them, so no attribute names them.
      for (const [name, one] of rel.endsWith('.ts') ? named : []) {
        if (!handlerName.test(name)) continue;
        if (ts.isShorthandPropertyAssignment(one)) add(node, 'handlers', name, { type: 'entry', span: span(one), shorthand: name });
        else if (ts.isPropertyAssignment(one) && fnLike(one.initializer)) add(node, 'handlers', name, { type: 'entry', span: span(one.initializer) });
      }
    }
    // The shortcut list of the app (core/shell/useKeys.ts): each pair is one thing to press on a keyboard.
    if (ts.isArrayLiteralExpression(node) && owner(node) === 'shortcuts' && ts.isStringLiteralLike(node.elements[0] ?? node)) {
      add(node, 'shortcuts', node.elements[0].getText().slice(1, -1), { type: 'shortcut', name: `keys ${node.elements[0].getText().slice(1, -1)}` });
    }
    const declared = ts.isFunctionDeclaration(node) ? node: ts.isVariableDeclaration(node) && node.initializer && ts.isArrowFunction(node.initializer) ? node : null;
    if (declared?.name && /^[A-Z][a-z]/.test(declared.name.getText()) && /<[A-Za-z>]/.test(declared.getText()) && rel.endsWith('x')) {
      components.push({ place: `${rel}#${declared.name.getText()}`, name: declared.name.getText(), from: position(declared.getStart(source)).line, to: position(declared.getEnd()).line });
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return { sites, components };
}

/** The code with every non-JSX registration wrapped, and where a column of the old code stands in the new one. */
export function rewrite(rel, text, marks) {
  const cuts = [];
  parse(rel, text).sites.forEach((site, order) => {
    if (!site.span) return;
    const [start, end] = site.span;
    const id = JSON.stringify(site.place);
    const [open, close] = site.type === 'listen' ? ['__qaOn(', `, ${site.event}, ${id})`]
      : site.type === 'unlisten' ? ['__qaOff(', `, ${site.event})`]
        : [`${site.shorthand ? `${site.shorthand}: ` : ''}__qaAt(`, `, ${id})`];
    cuts.push({ pos: start, text: open, rank: 1, order }, { pos: end, text: close, rank: 0, order: -order });
  });
  if (!cuts.length) return { code: text, shift: (line, col) => col };
  cuts.sort((a, b) => a.pos - b.pos || a.rank - b.rank || a.order - b.order);
  let code = '';
  let done = 0;
  for (const cut of cuts) {
    code += text.slice(done, cut.pos) + cut.text;
    done = cut.pos;
  }
  // The import stands at the end, so that no line moves.
  code += `${text.slice(done)}\nimport { at as __qaAt, on as __qaOn, off as __qaOff } from ${JSON.stringify(marks)};\n`;
  const starts = ts.createSourceFile(rel, text, ts.ScriptTarget.Latest).getLineStarts();
  const shift = (line, col) => {
    const from = starts[line - 1];
    return col + cuts.filter((cut) => cut.pos >= from && cut.pos < from + col - 1).reduce((sum, cut) => sum + cut.text.length, 0);
  };
  return { code, shift };
}
