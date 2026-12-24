import { IconCamera, IconFiles, IconFolder, IconPhoto } from '@tabler/icons-react';
import { useRef, type RefObject } from 'react';
import { isPhone, Row, Section, Sheet, usePc } from '../../../core/index.ts';
import type { Ref } from '../types/files.ts';
import { canPickFolder, hasCamera } from './lib/device.ts';
import { pickedFiles, pickedFolder } from './lib/tree.ts';
import { placeName } from './lib/words.ts';
import type { Picked } from './types.ts';

/** What this device can send, each with the browser's own chooser. What it cannot do is not there. */
export function SendSheet({ dir, onPicked, onClose }: { dir: Ref; onPicked: (picked: Picked) => void; onClose: () => void }) {
  const pc = usePc();
  const [photos, camera, files, folder] = [useRef<HTMLInputElement>(null), useRef<HTMLInputElement>(null), useRef<HTMLInputElement>(null), useRef<HTMLInputElement>(null)];
  const field = (ref: RefObject<HTMLInputElement | null>, label: string, read: (files: File[]) => Picked, more: Record<string, unknown> = {}) => (
    <input ref={ref} type="file" hidden aria-label={label} {...more} onChange={({ target }) => {
      const chosen = [...(target.files ?? [])];
      target.value = '';
      if (chosen.length) { onPicked(read(chosen)); onClose(); }
    }} />
  );
  return (
    <Sheet open onClose={onClose} title={`Send to ${placeName(pc.name, dir.path)}`} pc={pc.name}>
      <Section note={!isPhone && 'Or let files and folders go over the list, or paste them.'}>
        {isPhone && <Row icon={IconPhoto} title="Photos and videos" onClick={() => photos.current?.click()} />}
        {hasCamera() && <Row icon={IconCamera} title="Camera" onClick={() => camera.current?.click()} />}
        <Row icon={IconFiles} title="Files" onClick={() => files.current?.click()} />
        {canPickFolder() && <Row icon={IconFolder} title="A folder" onClick={() => folder.current?.click()} />}
      </Section>
      {field(photos, 'Photos and videos to send', pickedFiles, { multiple: true, accept: 'image/*,video/*' })}
      {field(camera, 'A picture from the camera', pickedFiles, { accept: 'image/*', capture: 'environment' })}
      {field(files, 'Files to send', pickedFiles, { multiple: true })}
      {field(folder, 'A folder to send', pickedFolder, { webkitdirectory: '' })}
    </Sheet>
  );
}
