import { toast } from '../../../core/index.ts';
import { checkBuild, newBuild } from '../../../core/shell/newBuild.ts';

/** A part of the app that is fetched only when he wants it. Without a connection it does not come: then he is told, and the page stays as it is. */
export async function late<T>(part: Promise<T>): Promise<T | null> {
  try { return await part; } catch {
    // After an update the part is gone for good, and the core says so (shell/newBuild.ts): a second sentence about the connection would be wrong.
    await checkBuild();
    if (!newBuild.get()) toast('This part of the app did not load. Try it again when the connection is back.', 'warn');
    return null;
  }
}
