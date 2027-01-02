import css from './name.module.css';

/** So many signs of its ending stay, as `brief` of the Files tab keeps them. */
const TAIL = 16;
/** A name that is no longer than this fits nearly everywhere and stays one piece. */
export const SHORT = 18;

/**
 * The name of a file, cut in the middle only where there is not room for all of it: its ending says what it is. `brief` of the Files tab cuts at a fixed length, which is
 * longer than a row of the tree holds, so the room decides here. `after`: what follows the name in the same line, and stays with its ending.
 */
export function FileName({ name, after = '' }: { name: string; after?: string }) {
  const signs = [...name];                               // an emoji is two units of a text: cut between them it would be two boxes
  if (signs.length <= SHORT) return <>{name}{after}</>;
  const at = signs.length - Math.min(TAIL, Math.ceil(signs.length / 2));
  return (
    // `data-word`: the two halves are one word, so they may touch (scripts/misfits.mjs).
    <span className={css.name} data-word>
      <span data-cut>{signs.slice(0, at).join('')}</span>
      <span>{signs.slice(at).join('')}{after}</span>
    </span>
  );
}
