/** Talks to the Parley API. Streams are read with fetch, because EventSource only does GET. */
import { EventSourceParserStream } from 'eventsource-parser/stream';
import type { components } from './api-types';
import type { ChatViewData, DealViewData, NewDeal, NewDealViewData, NewPractice } from './copilot';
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
  throw new Error(explain(detail) ?? `The server answered ${response.status}.`);
}

/** The server's reason in words: a message, or a list of form problems. */
function explain(detail: unknown): string | null {
  if (typeof detail === 'string') return detail;
  if (!Array.isArray(detail)) return null;
  return detail.map((d: { msg: string }) => d.msg.replace(/^Value error, /, '')).join(' ');
}

const post = (url: string, body?: unknown, signal?: AbortSignal, headers?: Record<string, string>) =>
  call(url, {
    method: 'POST',
    headers: { 'content-type': 'application/json', ...headers },
    body: JSON.stringify(body),
    signal,
  });

export const health = (api: string) =>
  call(`${api}/api/health`).then((r) => r.json() as Promise<{ brains: string }>);
export const createRoom = (api: string, room: NewRoom) =>
  post(`${api}/api/rooms`, room).then((r) => r.json() as Promise<RoomView>);
export const rewindRoom = (api: string, id: string, body: components['schemas']['Rewind']) =>
  post(`${api}/api/rooms/${id}/rewind`, body).then((r) => r.json() as Promise<RoomView>);

export const createDeal = (api: string, deal: NewDeal) =>
  post(`${api}/api/deals`, deal).then((r) => r.json() as Promise<NewDealViewData>);
/** Your key opens your deal; the other side's chat link does not have it. */
export const dealKey = (key: string) => ({ 'x-deal-key': key });
export const getDeal = (api: string, id: string, key: string) =>
  call(`${api}/api/deals/${id}`, { headers: dealKey(key) }).then((r) => r.json() as Promise<DealViewData>);
export const createPractice = (api: string, practice: NewPractice) =>
  post(`${api}/api/practice`, practice).then((r) => r.json() as Promise<RoomView>);
export const getChat = (api: string, id: string) =>
  call(`${api}/api/chat/${id}`).then((r) => r.json() as Promise<ChatViewData>);
export const sayInChat = (api: string, id: string, message: string) =>
  post(`${api}/api/chat/${id}`, { message }).then((r) => r.json() as Promise<ChatViewData>);

/** Reads server-sent events, waiting for `show` before taking the next one. A finished stream ends
 * with "end", a failed one with "error" and its reason; anything else was cut off on the way. */
export async function stream<E = RoomEvent>(
  url: string,
  show: (event: E) => Promise<void> | void,
  signal: AbortSignal,
  body?: unknown,
  headers?: Record<string, string>,
) {
  const response = await post(url, body, signal, headers);
  const reader = response
    .body!.pipeThrough(new TextDecoderStream())
    .pipeThrough(new EventSourceParserStream())
    .getReader();
  for (;;) {
    const { done, value } = await reader.read();
    if (signal.aborted) return;
    if (done) throw new Error('The connection ended before the agent finished. Please try again.');
    const event = JSON.parse(value.data);
    if (event.type === 'end') return;
    if (event.type === 'error') throw new Error(event.text);
    await show(event as E);
  }
}
