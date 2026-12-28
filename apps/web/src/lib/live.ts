/** Talks to the Parley API. Streams are read with fetch, because EventSource only does GET. */
import { EventSourceParserStream } from 'eventsource-parser/stream';
import type { components } from './api-types';
import type { RoomEvent } from './events';

export type RoomView = components['schemas']['RoomView'];
export type NewRoom = components['schemas']['NewRoom'];

async function call(url: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(url, init);
  if (response.ok) return response;
  const detail = await response
    .json()
    .then((body) => body.detail)
    .catch(() => null);
  throw new Error(typeof detail === 'string' ? detail : `The server answered ${response.status}.`);
}

const post = (url: string, body?: unknown, signal?: AbortSignal) =>
  call(url, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  });

export const health = (api: string) =>
  call(`${api}/api/health`).then((r) => r.json() as Promise<{ brains: string }>);
export const createRoom = (api: string, room: NewRoom) =>
  post(`${api}/api/rooms`, room).then((r) => r.json() as Promise<RoomView>);
export const rewindRoom = (api: string, id: string, body: components['schemas']['Rewind']) =>
  post(`${api}/api/rooms/${id}/rewind`, body).then((r) => r.json() as Promise<RoomView>);

/** Reads server-sent events, waiting for `show` before taking the next one. */
export async function stream(
  url: string,
  show: (event: RoomEvent) => Promise<void>,
  signal: AbortSignal,
  body?: unknown,
) {
  const response = await post(url, body, signal);
  const reader = response
    .body!.pipeThrough(new TextDecoderStream())
    .pipeThrough(new EventSourceParserStream())
    .getReader();
  for (;;) {
    const { done, value } = await reader.read();
    if (done || signal.aborted) return;
    await show(JSON.parse(value.data) as RoomEvent);
  }
}
