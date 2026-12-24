import { IconClipboard, IconCode, IconCopy, IconKeyboard, IconSearch, IconTerminal2, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { go, Row, Section, Sheet, SliderRow, TextRow, Toggle, useAct, usePc } from '../../../core/index.ts';
import { FONTS, hasEditor } from '../lib/kept.ts';

export type MoreProps = {
  id: string; root: boolean; claude: boolean; ended: boolean; title: string; folder: string; font: number; touch: boolean;
  onFont: (px: number) => void; onPaste: () => void; onFind: () => void; onCopyScreen: () => void; onKeys: () => void; onCommands: () => void; onCode: () => void;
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
    await act(verb('close'), { id: p.id, everything }, { vars: { title: p.title } });
    p.onClose();
    p.onClosed();
  };
  return (
    <Sheet open onClose={p.onClose} title={p.title} pc={pc.name}>
      <Section>
        <Row icon={IconSearch} title="Find in the history" onClick={then(p.onFind)} />
        <Row icon={IconClipboard} title="Paste" onClick={then(p.onPaste)} />
        <Row icon={IconCopy} title="Copy screen" onClick={then(p.onCopyScreen)} />
        <Row icon={IconTerminal2} title="Commands" onClick={then(p.onCommands)} />
        {p.touch && <Row icon={IconKeyboard} title="Key row" onClick={then(p.onKeys)} />}
        {hasEditor() && !p.root && <Row icon={IconCode} title="Code" note={p.folder} onClick={then(p.onCode)} />}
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
          <Row icon={IconTrash} danger title={p.ended ? 'Take it away' : 'Close'} onClick={end} />
        </Section>
      )}
    </Sheet>
  );
}
