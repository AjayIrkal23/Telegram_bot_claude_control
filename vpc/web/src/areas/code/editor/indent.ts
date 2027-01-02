import { indentService, syntaxTree } from '@codemirror/language';
import type { EditorState } from '@codemirror/state';

type SyntaxNode = ReturnType<ReturnType<typeof syntaxTree>['resolveInner']>;

const OPENS = /^[([{]$/;
const CLOSES = /^[)\]}]$/;
const COMMENT = /^(?:\/\/|\/\*|#)/;
/** How a text or a comment begins that may go over several lines. */
const LONG = /^(?:[a-z]{0,2}("""|''')|(`|\/\*))/i;

/** The place lies inside a text or comment over several lines, whose blanks are part of what it says. */
function inText(state: EditorState, { name, from, to }: SyntaxNode, pos: number): boolean {
  const begins = /String|Comment/.test(name) && LONG.exec(state.sliceDoc(from, Math.min(from + 5, to)));
  if (!begins) return false;
  const sign = begins[1] ?? begins[2];
  return to > pos || state.sliceDoc(Math.max(from + begins[0].length, to - sign.length), to) !== (sign === '/*' ? '*/' : sign);
}

/** Between the tags of an element, or behind one that nobody has closed yet. */
const inElement = ({ name, to, lastChild }: SyntaxNode, pos: number): boolean => name === 'JSXElement' && (to > pos || !/^JSX(?:Close|SelfClosing)Tag$/.test(lastChild!.name));

/**
 * A line below an open bracket goes one step in from the line that opened it, as in every editor that he knows. Where something follows the bracket, CodeMirror's languages
 * go under the bracket instead, which on a phone is half a screen of blanks. Where he has begun a line inside the bracket himself, the next one stands below that.
 * Everywhere else the language decides: in a long text above all, where a blank more or less would change what the program does.
 */
export const oneStepIn = indentService.of((context, pos) => {
  for (let node = syntaxTree(context.state).resolveInner(pos, -1); node.parent; node = node.parent) {
    if (inText(context.state, node, pos) || inElement(node, pos)) return undefined;
    const open = node.firstChild;
    if (!open || !OPENS.test(open.name) || open.to > pos) continue;
    const close = node.lastChild!;
    if (CLOSES.test(close.name) && close.to <= pos) continue;                  // closed before here
    const line = context.lineAt(open.from);
    const rest = line.text.slice(open.to - line.from).trim();
    if (!rest || COMMENT.test(rest)) return undefined;
    if (/^\s*[)\]}]/.test(context.textAfterPos(pos))) return context.lineIndent(open.from);
    for (let part = node.childBefore(pos); part && part.from > open.from; part = part.prevSibling) {
      const own = context.lineAt(part.from);
      if (own.from <= line.from) break;
      if (!own.text.slice(0, part.from - own.from).trim()) return context.lineIndent(part.from);
    }
    return context.lineIndent(open.from) + context.unit;
  }
  return undefined;
});
