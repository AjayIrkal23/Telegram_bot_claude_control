import { Button, Empty, ErrorState, Loading, useLink, useLinkState, usePc, type VpcError } from '../../core/index.ts';
import { tryNow } from '../../core/pages/Away.tsx';

/** The PC does not answer, and there is nothing older to show. */
export function NoAnswer({ note }: { note?: string }) {
  const pc = usePc();
  const link = useLink();
  return <Empty text={`${pc.name} does not answer.`} note={note} action={link && <Button onClick={() => tryNow(link)}>Try now</Button>} />;
}

type Props = {
  error: VpcError | null; again: () => void; shape?: 'rows' | 'tiles' | 'block'; count?: number;
  /** A part of a page that says above it that the PC does not answer. */
  part?: boolean;
};

/**
 * What stands where a page has nothing yet: bars while it reads, or what went wrong and a second try. A PC that does not answer
 * gets no bars, because nothing would fill them.
 */
export function Unread({ error, again, shape, count, part }: Props) {
  const { state } = useLinkState();
  if (state === 'offline') return part ? null : <NoAnswer />;
  // What this PC does not have, no second try brings.
  if (error) return <ErrorState error={error} onRetry={error.code === 'not_supported' ? undefined : again} />;
  return <Loading shape={shape} count={count} onRetry={again} />;
}
