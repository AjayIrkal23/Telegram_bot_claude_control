import { tg, url } from '../../core/index.ts';
import { many } from './lib/refs.ts';
import type { Ref } from './types/files.ts';

/**
 * Files on their way to this device. The only place of the app where one goes out. One file as it is, a folder or several as a zip, straight from the PC; the
 * address is good once and for a minute.
 */
export async function fetchFiles(refs: Ref[], { pc, root, act }: { pc: string; root: boolean; act: (id: string, args: object) => Promise<any> }): Promise<void> {
  const { url: path, name } = await act(root ? 'rfiles.download' : 'files.download', many(refs));
  const address = url(pc, path);
  if (tg?.initData && tg.isVersionAtLeast('8.0')) { tg.downloadFile({ url: address, file_name: name }); return; }
  const link = Object.assign(document.createElement('a'), { href: address, download: name, rel: 'noopener' });
  document.body.append(link);
  link.click();
  link.remove();
}
