import { useState } from 'react';
import { go, Row, Section, Sheet, SliderRow, TextRow, Toggle, useAct, usePc } from '../../../core/index.ts';
import { FONTS, hasEditor } from '../lib/kept.ts';
import { knownHome } from '../list/folders.tsx';
import { shortened } from '../paths/paths.ts';

export type MoreProps = {
  id: string; root: boolean; claude: boolean; ended: boolean; title: string; folder: string; font: number; touch: boolean;
  /** Without `onCopyScreen` there is nothing on the screen: the PC is locked. */
  onFont: (px: number) => void; onPaste: () => void; onFind: () => void; onCopyScreen?: () => void; onKeys: () => void; onCommands: () => void; onCode: () => void;
  onClosed: () => void; onClose: () => void;
};

/** Everything about one terminal that is not needed all the time. */
export function MoreSheet(p: MoreProps) {
  const pc = usePc();
  const act = useAct();
  const [everything, setEverything] = useState(false);
  const verb = (name: string) => `term.${p.root ? 'root.' : ''}${name}`;
  const then = (work: () => void) => () => { p.onClose(); work(); };
  const end = async () => {
    // The question of the registry says that what runs in it stops: of one that has ended nothing does, and its button has the words of the row.
    const before = p.ended ? 'Take {title} away on {pc}? Nothing runs in it any more, its text goes.' : undefined;
    await act(verb('close'), { id: p.id, everything }, { vars: { title: p.title }, before });
    p.onClose();
    p.onClosed();
  };
  return (
    <Sheet open onClose={p.onClose} title={p.title} pc={pc.name}>
      <Section>
        <Row title="Find in the history" onClick={then(p.onFind)} />
        {!p.ended && <Row title="Paste" onClick={then(p.onPaste)} />}
        {p.onCopyScreen && <Row title="Copy screen" onClick={then(p.onCopyScreen)} />}
        {!p.ended && <Row title="Commands" onClick={then(p.onCommands)} />}
        {p.touch && !p.ended && <Row title="Key row" onClick={then(p.onKeys)} />}
        {hasEditor() && !p.root && <Row title="Code" note={shortened(p.folder, knownHome(pc.name))} onClick={then(p.onCode)} />}
      </Section>
      <Section>
        <SliderRow label="Font size" value={p.font} min={FONTS.least} max={FONTS.most} step={1} unit="px" live onChange={p.onFont} />
        {!p.claude && <TextRow label="Name" value={p.title} maxLength={60} onSave={(title) => act(verb('rename'), { id: p.id, title })} />}
      </Section>
      {p.claude ? (
        <Section>
          <Row title="Close this view" note="Claude goes on" onClick={then(p.onClosed)} />
          <Row title="Stop or restart Claude" onClick={then(() => go([pc.name, 'settings', 'claude']))} />
        </Section>
      ) : (
        <Section>
          {!p.ended && !p.root && (
            <Row title="Also stop what it started" note="Programs that went on by themselves, with nohup or in the background"
              end={<Toggle label="Also stop what it started" checked={everything} onChange={setEverything} />} />
          )}
          <Row danger title={p.ended ? 'Take it away' : 'Close'} onClick={end} />
        </Section>
      )}
    </Sheet>
  );
}
