import { IconCode } from '@tabler/icons-react';
import { lazy, Suspense } from 'react';
import { Loading, type AreaDef } from '../../core/index.ts';
import { getLinks } from '../../core/state/app.ts';
import { readKept } from './lib/kept.ts';

// The editor is not in the first load of the app: it comes when a file is opened.
const Page = lazy(() => import('./CodePage.tsx'));

/** What was open last on each PC. Behind the unlock like every other name of the PC; two of one name say in which folder each lies. */
const projects = () => getLinks().filter((link) => link.get().unlocked).flatMap(({ pc }) => {
  const { recent } = readKept(pc.name);
  const twice = (name: string) => recent.filter((one) => one.name === name).length > 1;
  return recent.map(({ name, root }) => ({
    label: twice(name) ? `${name}, ${root.split(/[\\/]/).at(-2)}` : name, words: `code project ${root}`, path: ['files', 'code', root], pc: pc.name,
  }));
});

const area: AreaDef = {
  id: 'code', tab: 'files', title: 'Code', icon: IconCode, order: 41,
  Page: ({ rest }) => <Suspense fallback={<Loading shape="block" />}><Page rest={rest} /></Suspense>,
  get search() { return [{ label: 'Code', words: 'editor project source file edit git changes', path: ['files', 'code'] }, ...projects()]; },
};
export default area;
