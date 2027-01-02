import { HighlightStyle, syntaxHighlighting } from '@codemirror/language';
import type { Extension } from '@codemirror/state';
import { EditorView } from '@codemirror/view';
import { tags } from '@lezer/highlight';

/** The colours of code are the designer's: `styles/code.css`. */
const color = (name: string): string => `var(--code-${name})`;

const colors = HighlightStyle.define([
  { tag: [tags.keyword, tags.modifier, tags.operatorKeyword, tags.controlKeyword, tags.definitionKeyword, tags.moduleKeyword, tags.self], color: color('keyword') },
  { tag: [tags.string, tags.special(tags.string), tags.regexp, tags.character, tags.attributeValue, tags.docString, tags.inserted], color: color('string') },
  { tag: [tags.number, tags.integer, tags.float, tags.bool, tags.null, tags.escape, tags.color, tags.unit], color: color('number') },
  { tag: [tags.typeName, tags.className, tags.namespace, tags.tagName, tags.standard(tags.typeName), tags.annotation], color: color('type') },
  { tag: [tags.constant(tags.variableName), tags.standard(tags.name), tags.atom, tags.attributeName, tags.labelName, tags.macroName], color: color('constant') },
  { tag: [tags.definition(tags.propertyName), tags.special(tags.propertyName)], color: color('constant') },
  { tag: [tags.function(tags.variableName), tags.function(tags.propertyName), tags.function(tags.definition(tags.variableName))], color: color('function') },
  // A name of its own, because it is the palest colour: on the ground of a changed line it takes a stronger one.
  { tag: [tags.comment, tags.lineComment, tags.blockComment, tags.docComment, tags.meta, tags.processingInstruction, tags.documentMeta], class: 'cm-remark' },
  { tag: tags.heading, color: color('keyword'), fontWeight: '700' },
  { tag: tags.strong, fontWeight: '700' }, { tag: tags.emphasis, fontStyle: 'italic' }, { tag: tags.strikethrough, textDecoration: 'line-through' },
  { tag: [tags.link, tags.url], color: color('keyword'), textDecoration: 'underline' },
  { tag: [tags.deleted, tags.invalid], color: 'var(--danger)' },
]);

const mix = (of: string, percent: number): string => `color-mix(in srgb, ${of} ${percent}%, transparent)`;
const ADDED = 'var(--term-green)';
const REMOVED = 'var(--term-red)';
const GROUND = 'var(--term-ground)';

const parts = EditorView.theme({
  '&': { height: '100%', color: 'var(--term-text)', backgroundColor: GROUND, fontSize: 'var(--code-size)' },
  '&.cm-focused': { outline: 'none' },
  '.cm-scroller': { fontFamily: 'var(--term)', lineHeight: 'var(--code-line-height)', overscrollBehavior: 'contain', scrollbarWidth: 'thin' },
  '.cm-content': { padding: 'var(--space-4) 0', caretColor: 'var(--term-cursor)', '-webkit-user-select': 'text', userSelect: 'text' },
  '.cm-line': { padding: '0 var(--code-side)' },
  '.cm-remark': { color: color('comment') },
  '.cm-cursor, .cm-dropCursor': { borderLeft: '2px solid var(--term-cursor)' },
  '& > .cm-scroller > .cm-selectionLayer .cm-selectionBackground, &.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground': { background: 'var(--term-select)' },
  '.cm-content ::selection': { backgroundColor: 'var(--term-select)' },
  '.cm-activeLine': { backgroundColor: 'var(--softer)' },
  '.cm-gutters': { border: '0', color: color('line'), backgroundColor: GROUND },
  '.cm-activeLineGutter': { color: 'var(--text)', backgroundColor: 'var(--softer)' },
  '.cm-lineNumbers .cm-gutterElement': { minWidth: '3ch', padding: '0 var(--space-4) 0 var(--space-10)', fontVariantNumeric: 'tabular-nums' },
  // `inset` draws the mark without taking room, so a line does not move when it changes.
  '.cm-lineNumbers .cm-since': { boxShadow: `inset 2px 0 ${ADDED}` },
  '.cm-lineNumbers .cm-less': { boxShadow: `inset 0 2px ${REMOVED}` },
  '.cm-foldGutter .cm-gutterElement': { minWidth: '1.6ch', cursor: 'pointer', textAlign: 'center' },
  '.cm-foldPlaceholder': { padding: '0 0.6ch', border: '0', borderRadius: 'min(var(--corner), 4px)', color: 'var(--hint)', backgroundColor: 'var(--soft)' },
  '.cm-matchingBracket, &.cm-focused .cm-matchingBracket': { color: 'inherit', backgroundColor: 'var(--pressed)' },
  '.cm-nonmatchingBracket, &.cm-focused .cm-nonmatchingBracket': { color: 'var(--danger)', backgroundColor: 'transparent' },
  '.cm-selectionMatch': { backgroundColor: 'var(--soft)' },
  '.cm-searchMatch': { backgroundColor: color('find'), outline: 'none' },
  '.cm-searchMatch-selected': { color: color('find-text'), backgroundColor: color('find-now') },
  '.cm-searchMatch-selected *': { color: 'inherit' },
  '.cm-specialChar': { color: 'var(--danger)' },
  '.cm-trailingSpace': { backgroundColor: mix(REMOVED, 30) },
  '.cm-highlightSpace': { backgroundImage: 'radial-gradient(circle at 50% 55%, var(--hint) 8%, transparent 12%)' },
  '.cm-flash': { backgroundColor: mix(ADDED, 20) },
  '.cm-panels': { zIndex: '2', color: 'var(--text)', backgroundColor: 'transparent' },
  '.cm-panels-top': { border: '0' },

  // Two versions. The ground says whose line it is, the darker one inside it which words; those are written in the strongest colour.
  '&.cm-merge-b .cm-changedLine': { backgroundColor: mix(ADDED, 9) },
  '.cm-deletedChunk, &.cm-merge-a .cm-changedLine': { backgroundColor: mix(REMOVED, 9) },
  '&.cm-merge-b .cm-changedText': { background: mix(ADDED, 20) },
  '.cm-deletedChunk .cm-deletedText, &.cm-merge-a .cm-changedText': { background: mix(REMOVED, 20) },
  '.cm-changedText, .cm-changedText *, .cm-deletedText, .cm-deletedText *': { color: 'var(--term-text)' },
  '.cm-changedLine .cm-remark, .cm-deletedChunk .cm-remark, .cm-came .cm-remark, .cm-went .cm-remark': { color: 'color-mix(in srgb, var(--hint), var(--term-text))' },
  '.cm-came': { backgroundColor: mix(ADDED, 9), boxShadow: `inset 3px 0 ${ADDED}` }, '.cm-went': { backgroundColor: mix(REMOVED, 9), boxShadow: `inset 3px 0 ${REMOVED}` },
  '&.cm-merge-b .cm-changedLineGutter': { background: ADDED }, '.cm-deletedLineGutter, &.cm-merge-a .cm-changedLineGutter': { background: REMOVED },
  '.cm-deletedChunk': { paddingLeft: 'var(--code-side)' },
  // `diff/twoVersions.ts` sets the exact indent; this one holds for lines that come later, with a tap on "more lines". In two columns the same name is a mark inside the line.
  '.cm-deletedChunk .cm-deletedLine': { paddingLeft: '4ch', textIndent: '-4ch' },
  '.cm-deletedChunk .cm-chunkButtons': { position: 'static', display: 'flex', flexWrap: 'wrap', gap: 'var(--space-8)', padding: 'var(--space-4) 0' },
  '.cm-deletedChunk .cm-chunkButtons button': {
    minHeight: 'var(--target)', margin: '0', padding: '0 var(--space-12)', borderRadius: 'var(--corner)', color: 'var(--text)', background: 'var(--button-ground)', boxShadow: 'var(--button-edge)',
    font: '500 var(--size-label) var(--font)',
  },
  '.cm-collapsedLines': { display: 'flex', alignItems: 'center', minHeight: 'var(--target)', padding: '0 var(--code-side)', color: 'var(--hint)', background: 'var(--soft)', fontFamily: 'var(--font)', cursor: 'pointer' },
  // The sign that the merge view sets on both sides is in no font of the app, and showed as an empty box.
  '.cm-collapsedLines:before, .cm-collapsedLines:after': { content: 'none' },
});

export const look: Extension = [parts, syntaxHighlighting(colors)];
