/** "Lock everything" also throws away a PIN that was typed and waits to be sent again (contracts 7). */
const waiting = new Set<() => void>();

export function onForgetTyped(forget: () => void): () => void {
  waiting.add(forget);
  return () => { waiting.delete(forget); };
}

export const forgetTypedPins = (): void => waiting.forEach((forget) => forget());
