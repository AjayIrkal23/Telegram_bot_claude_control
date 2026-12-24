import { HighlightStyle, syntaxHighlighting } from '@codemirror/language';
import type { Extension } from '@codemirror/state';
import { EditorView } from '@codemirror/view';
import { tags } from '@lezer/highlight';

/** The colours of code are the designer's (`--code-…` in `styles/`); until such a name is there, one that every page has. */
const color = (name: string, otherwise: string): string => `var(--code-${name}, var(--${otherwise}))`;

const colors = HighlightStyle.define([
  { tag: [tags.keyword, tags.modifier, tags.operatorKeyword, tags.controlKeyword, tags.definitionKeyword, tags.moduleKeyword, tags.self], color: color('keyword', 'link') },
  { tag: [tags.string, tags.special(tags.string), tags.regexp, tags.character, tags.attributeValue, tags.docString, tags.inserted], color: color('string', 'line') },
  { tag: [tags.number, tags.integer, tags.float, tags.bool, tags.null, tags.escape, tags.color, tags.unit], color: color('number', 'line') },
  { tag: [tags.typeName, tags.className, tags.namespace, tags.tagName, tags.standard(tags.typeName), tags.annotation], color: color('type', 'link') },
  { tag: [tags.constant(tags.variableName), tags.standard(tags.name), tags.atom, tags.attributeName, tags.labelName, tags.macroName], color: color('constant', 'line') },
  { tag: [tags.definition(tags.propertyName), tags.special(tags.propertyName)], color: color('constant', 'text') },
  { tag: [tags.function(tags.variableName), tags.function(tags.propertyName), tags.function(tags.definition(tags.variableName))], color: color('function', 'text') },
  { tag: [tags.comment, tags.lineComment, tags.blockComment, tags.docComment, tags.meta, tags.processingInstruction, tags.documentMeta], color: color('comment', 'hint') },
  { tag: tags.heading, color: color('keyword', 'link'), fontWeight: '700' },
  { tag: tags.strong, fontWeight: '700' }, { tag: tags.emphasis, fontStyle: 'italic' }, { tag: tags.strikethrough, textDecoration: 'line-through' },
  { tag: [tags.link, tags.url], color: color('keyword', 'link'), textDecoration: 'underline' },
  { tag: [tags.deleted, tags.invalid], color: 'var(--danger)' },
]);

const mix = (of: string, percent: number): string => `color-mix(in srgb, ${of} ${percent}%, transparent)`;
const ADDED = 'var(--term-green, var(--line))';
const REMOVED = 'var(--term-red, var(--danger))';

const parts = EditorView.theme({
  '&': { height: '100%', color: 'var(--term-text, var(--text))', backgroundColor: 'var(--term-ground, var(--card))', fontSize: 'var(--code-size)' },
  '&.cm-focused': { outline: 'none' },
  '.cm-scroller': { fontFamily: 'var(--term)', lineHeight: 'var(--code-line-height)', overscrollBehavior: 'contain', scrollbarWidth: 'thin' },
  '.cm-content': { padding: 'var(--space-4) 0', caretColor: 'var(--term-cursor, var(--text))', '-webkit-user-select': 'text', userSelect: 'text' },
  '.cm-line': { padding: '0 var(--code-side)' },
  '.cm-cursor, .cm-dropCursor': { borderLeft: '2px solid var(--term-cursor, var(--text))' },
  '& > .cm-scroller > .cm-selectionLayer .cm-selectionBackground, &.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground': { background: 'var(--term-select, var(--pressed))' },
  '.cm-content ::selection': { backgroundColor: 'var(--term-select, var(--pressed))' },
  '.cm-activeLine': { backgroundColor: 'var(--softer)' },
  '.cm-gutters': { border: '0', color: color('line', 'hint'), backgroundColor: 'var(--term-ground, var(--card))' },
  '.cm-activeLineGutter': { color: 'var(--text)', backgroundColor: 'var(--softer)' },
  '.cm-lineNumbers .cm-gutterElement': { minWidth: '3ch', padding: '0 var(--space-4) 0 var(--space-10)', fontVariantNumeric: 'tabular-nums' },
  // `inset` draws the mark without taking room, so a line does not move when it changes.
  '.cm-lineNumbers .cm-since': { boxShadow: `inset 2px 0 ${ADDED}` },
  '.cm-lineNumbers .cm-less': { boxShadow: `inset 0 -2px ${REMOVED}` },
  '.cm-foldGutter .cm-gutterElement': { minWidth: '1.6ch', cursor: 'pointer', textAlign: 'center' },
  '.cm-foldPlaceholder': { padding: '0 0.6ch', border: '0', borderRadius: 'min(var(--corner), 4px)', color: 'var(--hint)', backgroundColor: 'var(--soft)' },
  '.cm-matchingBracket, &.cm-focused .cm-matchingBracket': { color: 'inherit', backgroundColor: 'var(--pressed)' },
  '.cm-nonmatchingBracket, &.cm-focused .cm-nonmatchingBracket': { color: 'var(--danger)', backgroundColor: 'transparent' },
  '.cm-selectionMatch': { backgroundColor: 'var(--soft)' },
  '.cm-searchMatch': { backgroundColor: color('find', 'soft'), outline: 'none' },
  '.cm-searchMatch-selected': { color: color('find-text', 'on-fill'), backgroundColor: color('find-now', 'fill') },
  '.cm-searchMatch-selected *': { color: 'inherit' },
  '.cm-specialChar': { color: 'var(--danger)' },
  '.cm-trailingSpace': { backgroundColor: mix(REMOVED, 30) },
  '.cm-highlightSpace': { backgroundImage: 'radial-gradient(circle at 50% 55%, var(--hint) 8%, transparent 12%)' },
  '.cm-flash': { backgroundColor: mix(ADDED, 20) },
  '.cm-panels': { zIndex: '2', color: 'var(--text)', backgroundColor: 'transparent' },
  '.cm-panels-top': { border: '0' },
  // Two versions: only the words of the merge package are taken away, its colours come from here.
  '.cm-insertedLine, .cm-changedLine, &.cm-merge-b .cm-changedLine': { backgroundColor: `${mix(ADDED, 14)} !important` },
  '.cm-deletedChunk, .cm-deletedLine, &.cm-merge-a .cm-changedLine': { backgroundColor: `${mix(REMOVED, 14)} !important` },
  '.cm-changedText, &.cm-merge-b .cm-changedText, .cm-insertedLine .cm-changedText': { background: `${mix(ADDED, 26)} !important` },
  '.cm-deletedText, &.cm-merge-a .cm-changedText, .cm-deletedChunk .cm-deletedText': { background: `${mix(REMOVED, 26)} !important` },
  '.cm-changedLineGutter': { background: ADDED }, '.cm-deletedLineGutter, &.cm-merge-a .cm-changedLineGutter': { background: REMOVED },
  '.cm-deletedChunk': { paddingLeft: 'var(--code-side)' },
  '.cm-deletedChunk .cm-chunkButtons': { position: 'static', display: 'flex', flexWrap: 'wrap', gap: 'var(--space-8)', padding: 'var(--space-4) 0' },
  '.cm-collapsedLines': { padding: 'var(--space-6) var(--code-side)', color: 'var(--hint)', background: 'var(--soft)', fontFamily: 'var(--font)', cursor: 'pointer' },
});

export const look: Extension = [parts, syntaxHighlighting(colors)];
