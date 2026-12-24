import { Row } from '../../../core/index.ts';
import css from '../claude.module.css';

/** The line of a card that has nothing to show. */
export const None = ({ text }: { text: string }) => <Row title={<span className={css.none}>{text}</span>} />;
