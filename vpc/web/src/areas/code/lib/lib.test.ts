import { highlightTree } from '@lezer/highlight';
import { EditorState, Text } from '@codemirror/state';
import { ensureSyntaxTree, HighlightStyle } from '@codemirror/language';
import { tags } from '@lezer/highlight';
import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { placeIn } from '../editor/commands.ts';
import { keep, readKept, withRecent } from './kept.ts';
import { indentOf, languageOf, LANGUAGES, loadLanguage, PLAIN } from './languages.ts';
import { holdsSecret } from './secrets.ts';
import { changesTo, give, sha256, take, tooLong } from './shape.ts';

test('a text goes in and comes out to the byte, whatever its line ends are', () => {
  for (const text of ['', '\n', 'a', 'a\r\nb\r\n', 'a\nb', 'a\r\nb\nc\r\n', 'a\rb', '\r\n', '\ufeffa\r\nb', '\ufeff', 'a\r\r\nb\r\n', 'ä 😀\u2028\x0c\x01\n']) {
    const { doc, shape } = take(text);
    expect(give(doc, shape)).toBe(text);
  }
  expect(take('a\r\nb\r\n').doc.lines).toBe(3);
  expect(take('a\r\nb\nc\r\n').doc.line(1).text).toBe('a\r');           // the odd one stands there as a sign
  expect(take('a\r\nb\nc\r\n').doc.lines).toBe(4);                       // and the lines are counted as the search of the PC counts them
});

test('from one version to the next in small steps', () => {
  const now = Text.of(['one', 'two', 'three', 'four']);
  for (const next of [Text.of(['one', 'new', 'two', 'three', 'four']), Text.of(['']), Text.of(['one\r', 'two', 'three', 'four']), Text.of(['completely', 'something', 'else'])]) {
    const set = changesTo(now, next);
    expect(set.apply(now).eq(next)).toBe(true);
  }
  expect(changesTo(now, now).empty).toBe(true);
  expect(changesTo(now, Text.of(['one', 'new', 'two', 'three', 'four'])).mapPos(now.length)).toBe(now.length + 4);
});

test('what does not fit into one message is not sent', async () => {
  expect(tooLong('x'.repeat(2 * 1024 * 1024))).toBe('');
  expect(tooLong('x'.repeat(2 * 1024 * 1024 + 1))).toMatch(/up to 2 MB/);
  expect(tooLong('ü'.repeat(1024 * 1024 + 1))).toMatch(/up to 2 MB/);
  expect(tooLong('\x01'.repeat(1024 * 1024))).toMatch(/special signs/);
  expect([tooLong('x'.repeat(262_144), 262_144), tooLong('x'.repeat(262_145), 262_144)]).toEqual(['', expect.stringMatching(/256 KB/)]);
  expect(await sha256('ä')).toBe('33e6d73fee82904c8d7afb78de1154d1e8dc2a0edb08120e63df5b9385c2d9cc');          // sha256sum of the two bytes
});

test('the language of a file, by its name and by its first line', () => {
  const names: Record<string, string> = {
    'app.ts': 'TypeScript', 'App.tsx': 'TSX', 'a.mjs': 'JavaScript', 'a.jsx': 'JSX', 'guard.py': 'Python', 'main.go': 'Go', 'package.json': 'JSON', 'compose.yaml': 'YAML', 'a.scss': 'CSS',
    'index.html': 'HTML', 'README.MD': 'Markdown', 'a.sql': 'SQL', 'deploy.sh': 'Shell', '.zshrc': 'Shell', Dockerfile: 'Dockerfile', 'Dockerfile.dev': 'Dockerfile', 'pyproject.toml': 'TOML',
    'uv.lock': 'TOML', '.env': 'INI', '.env.local': 'INI', 'vpc.service': 'INI', 'xauusd.pine': PLAIN, LICENSE: PLAIN, 'a.unknown': PLAIN,
  };
  for (const [name, language] of Object.entries(names)) expect([name, languageOf(name, '')]).toEqual([name, language]);
  for (const [line, language] of [['#!/usr/bin/env python3', 'Python'], ['#!/bin/bash -e', 'Shell'], ['#!/usr/bin/env -S node --test', 'JavaScript'], ['#!/usr/bin/zsh', 'Shell'], ['#! /usr/bin/python3.12', 'Python'], ['# a note', PLAIN]]) {
    expect([line, languageOf('run', line)]).toEqual([line, language]);
  }
});

const SAMPLES: Record<string, string> = {
  TypeScript: 'const a: number = 1; // x', TSX: 'const a = <b c="d">{1}</b>;', JavaScript: 'let a = "b";', JSX: 'let a = <b/>;', Python: 'def a():\n  return "b"', Go: 'package main\nfunc a() int { return 1 }',
  JSON: '{"a": 1}', YAML: 'a: "b" # c', CSS: 'a { color: red; }', HTML: '<p class="a">b</p>', Markdown: '# a\n**b**', SQL: "SELECT 1 FROM a WHERE b = 'c'", Shell: 'if [ -f a ]; then echo "b"; fi # c',
  Dockerfile: 'FROM node:24\nRUN npm ci', TOML: 'a = "b" # c', INI: 'a=b\n# c',
};
test.each(LANGUAGES.map(({ name }) => name))('%s colours its text', async (name) => {
  const doc = SAMPLES[name];
  const state = EditorState.create({ doc, extensions: [(await loadLanguage(name))!] });
  const seen: string[] = [];
  const every = HighlightStyle.define([tags.keyword, tags.string, tags.number, tags.comment, tags.typeName, tags.tagName, tags.propertyName, tags.heading, tags.strong, tags.bool, tags.atom, tags.variableName, tags.definition(tags.propertyName), tags.color].map((tag, i) => ({ tag, class: `c${i}` })));
  highlightTree(ensureSyntaxTree(state, doc.length, 5000)!, every, (from, to) => seen.push(doc.slice(from, to)));
  expect(seen.length).toBeGreaterThan(0);
});
test('a language that does not come leaves the text as it is', async () => { expect(await loadLanguage(PLAIN)).toBeNull(); });

test('one step to the right is what the file has', () => {
  expect(indentOf(['a:', '  b:', '    c: 1'], 'YAML')).toBe('  ');
  expect(indentOf(['def a():', '    if b:', '        c()', '    return'], 'Python')).toBe('    ');
  expect(indentOf(['func a() {', '\treturn', '}'], 'Go')).toBe('\t');
  expect(indentOf(['/**', ' * a', ' */', 'function a() {', '   b();', '}'], 'TypeScript')).toBe('   ');
  expect([indentOf([], 'Go'), indentOf(['x'], 'Python'), indentOf(['x'], 'TypeScript')]).toEqual(['\t', '    ', '  ']);
});

test('what looks like a secret is one here and on the PC', () => {
  const cases = JSON.parse(readFileSync('../tests/data/code/secrets.json', 'utf8')) as [string, boolean][];
  expect(cases.length).toBeGreaterThan(10);
  for (const [text, secret] of cases) expect([text, holdsSecret(`before ${text}\nafter`)]).toEqual([text, secret]);
  // The word KEY within the 60 signs from -----BEGIN, to the sign, as `mask.holds_secret` counts them.
  expect([47, 48].map((far) => holdsSecret(`-----BEGIN${' '.repeat(far)}KEY`))).toEqual([true, false]);
});

test('"42:7" is a place, words are none', () => {
  expect(placeIn('42')).toEqual({ line: 42, col: 0 });
  expect(placeIn(':42:7')).toEqual({ line: 42, col: 6 });
  expect(placeIn(' 42, 7 ')).toEqual({ line: 42, col: 6 });
  for (const text of ['', '0', 'a', '4a', '-3']) expect(placeIn(text)).toBeNull();
});

test('what this device remembers is not believed', () => {
  const project = { root: '/p', name: 'p', git: true };
  keep('mercy', { ...readKept('mercy'), files: [{ path: '/p/a.ts', line: 3 }], active: '/p/a.ts', project, tree: 20, way: 'beside', font: 15, wrap: false });
  expect(readKept('mercy')).toMatchObject({ files: [{ path: '/p/a.ts', line: 3 }], active: '/p/a.ts', project, tree: 20, way: 'beside', font: 15, wrap: false });
  expect(readKept('girni').files).toEqual([]);
  for (const text of ['no json', '[]', 'null', '{"files": 1, "tree": 999, "part": "x", "font": -1, "project": {"root": 1}}', JSON.stringify({ files: Array.from({ length: 99 }, () => ({ path: '/a' })) })]) {
    localStorage.setItem('vpc-code:mercy', text);
    const kept = readKept('mercy');
    expect([kept.tree, kept.part, kept.font, kept.project]).toEqual([16, 0.35, null, null]);
    expect(kept.files.length).toBeLessThanOrEqual(12);
  }
  expect(withRecent([{ ...project, root: '/q' }, project], project).map(({ root }) => root)).toEqual(['/p', '/q']);
});
