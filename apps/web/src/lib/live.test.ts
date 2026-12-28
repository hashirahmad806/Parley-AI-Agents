import { afterEach, describe, expect, it, vi } from 'vitest';
import { stream } from './live';

const serve = (...events: object[]) => {
  const body = events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join('');
  vi.stubGlobal('fetch', async () => new Response(body));
};

describe('stream', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('fails with the reason when the server sends an error', async () => {
    serve({ type: 'status' }, { type: 'error', message: 'The free AI limit is used up.' });
    const shown: unknown[] = [];
    const read = stream(
      '/run',
      (event) => {
        shown.push(event);
      },
      new AbortController().signal,
    );
    await expect(read).rejects.toThrow('The free AI limit is used up.');
    expect(shown).toEqual([{ type: 'status' }]);
  });
});
