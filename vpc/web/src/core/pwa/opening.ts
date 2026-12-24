/**
 * What the app offers by itself (a passkey, installing, notifications) never follows one another: one opening of the app brings one at
 * most (ui-shell.md 10.5). Each offer looks here first and notes itself.
 */
let offered = false;
export const mayOffer = (): boolean => !offered;
export const noteOffer = (): void => { offered = true; };
/** Only for tests: the app is opened anew. */
export const openAnew = (): void => { offered = false; };
