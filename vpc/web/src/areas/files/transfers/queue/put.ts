import { url } from '../../../../core/index.ts';
import { VpcError } from '../lib/core.ts';

export type Came = { saved?: string; offset: number; checked?: boolean };
/** The address is over: a new one has to be asked for. */
export class Over extends Error {}
export class LineBroke extends Error {}

const requests = new Map<number, XMLHttpRequest>();
export const cutRequest = (id: number): void => requests.get(id)?.abort();

/**
 * The rest of a file from `offset`, in one body, which the browser reads from the disk while it sends. `body` null only asks how much is there. XMLHttpRequest,
 * because `fetch` says nothing about how far a body is.
 */
export function put(id: number, pc: string, address: string, { body, offset, sum }: { body: Blob | null; offset: number; sum: string }, tell: (sent: number) => void): Promise<Came> {
  return new Promise((done, fail) => {
    const request = new XMLHttpRequest();
    const broken = () => fail(new LineBroke());
    requests.set(id, request);
    request.open('PUT', url(pc, `${address}?sum=${sum}`));
    request.setRequestHeader('X-Offset', String(offset));
    request.responseType = 'json';
    if (body) request.upload.onprogress = ({ loaded }) => { if (loaded) tell(offset + loaded); };
    request.onload = () => {
      const { response, status } = request;
      if (status === 200 && response) done({ offset, ...response });
      else if (status === 404) fail(new Over());
      else if (response?.code) fail(new VpcError(response.code, response.msg, response.extra ?? {}));
      else broken();
    };
    request.onerror = request.onabort = request.ontimeout = broken;
    request.onloadend = () => { if (requests.get(id) === request) requests.delete(id); };
    request.send(body);
  });
}
