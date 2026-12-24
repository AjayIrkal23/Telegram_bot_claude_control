import { VpcError } from '../../../core/index.ts';

export const asError = (error: unknown): VpcError => (error instanceof VpcError ? error : new VpcError('failed', error instanceof Error ? error.message : String(error)));
