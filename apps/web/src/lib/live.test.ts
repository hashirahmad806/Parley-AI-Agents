import { afterEach, describe, expect, it, vi } from 'vitest';
import { stream } from './live';

const answer = (...events: object[]) => {
  const body = events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join('');
  vi.stubGlobal('fetch', () => Promise.resolve(new Response(body)));
};
const read = async () => {
  const seen: unknown[] = [];
  await stream('/run', (event) => void seen.push(event), new AbortController().signal);
  return seen;
};

afterEach(() => vi.unstubAllGlobals());

describe('stream', () => {
  it('shows every event up to the end', async () => {
    answer({ type: 'status' }, { type: 'end' });
    expect(await read()).toEqual([{ type: 'status' }]);
  });

  it('throws the reason the server gives', async () => {
    answer({ type: 'status' }, { type: 'error', text: 'The limit is used up.' });
    await expect(read()).rejects.toThrow('The limit is used up.');
  });

  it('says so when the connection is cut before the end', async () => {
    answer({ type: 'status' });
    await expect(read()).rejects.toThrow('before the agent finished');
  });
});
