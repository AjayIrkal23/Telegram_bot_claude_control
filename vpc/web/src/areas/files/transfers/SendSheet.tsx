import { useRef, type RefObject } from 'react';
import { isPhone, Row, Section, Sheet, usePc, useSession } from '../../../core/index.ts';
import type { Ref } from '../types/files.ts';
import { canPickFolder, hasCamera } from './lib/device.ts';
import { pickedFiles, pickedFolder } from './lib/tree.ts';
import { placeName } from './lib/words.ts';
import type { Picked } from './types.ts';

/** What can come into the folder: a new one, and what this device can send, each with the browser's own chooser. What does not go is not there. */
export function SendSheet({ dir, root, onPicked, onFolder, onClose }: { dir: Ref; root: boolean; onPicked: (picked: Picked) => void; onFolder: () => void; onClose: () => void }) {
  const pc = usePc();
  const { actions } = useSession();
  const [photos, camera, files, folder] = [useRef<HTMLInputElement>(null), useRef<HTMLInputElement>(null), useRef<HTMLInputElement>(null), useRef<HTMLInputElement>(null)];
  const has = (verb: string) => actions.has(`${root ? 'rfiles' : 'files'}.${verb}`);
  const field = (ref: RefObject<HTMLInputElement | null>, label: string, read: (files: File[]) => Picked, more: Record<string, unknown> = {}) => (
    <input ref={ref} type="file" hidden aria-label={label} {...more} onChange={({ target }) => {
      const chosen = [...(target.files ?? [])];
      target.value = '';
      if (chosen.length) { onPicked(read(chosen)); onClose(); }
    }} />
  );
  return (
    <Sheet open onClose={onClose} title={`Add to ${placeName(pc.name, dir.path)}`} pc={pc.name} danger={root}>
      {has('upload') && (
        <Section title="Send from this device" note={!isPhone && 'Or let files and folders go over the list, or paste them.'}>
          {isPhone && <Row title="Photos and videos" onClick={() => photos.current?.click()} />}
          {hasCamera() && <Row title="Camera" onClick={() => camera.current?.click()} />}
          <Row title="Files" onClick={() => files.current?.click()} />
          {canPickFolder() && <Row title="A folder" onClick={() => folder.current?.click()} />}
        </Section>
      )}
      {has('mkdir') && <Section><Row title="New folder" onClick={onFolder} /></Section>}
      {field(photos, 'Photos and videos to send', pickedFiles, { multiple: true, accept: 'image/*,video/*' })}
      {field(camera, 'A picture from the camera', pickedFiles, { accept: 'image/*', capture: 'environment' })}
      {field(files, 'Files to send', pickedFiles, { multiple: true })}
      {field(folder, 'A folder to send', pickedFolder, { webkitdirectory: '' })}
    </Sheet>
  );
}
