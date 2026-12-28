/** Shows events at a pace people can follow. Recorded and live runs use the same pacing. */
import type { RoomEvent } from './events';

const PACE: Partial<Record<RoomEvent['type'], number>> = {
  status: 250,
  research: 500,
  turn: 900,
  referee: 700,
  approval_required: 300,
};

/** Speed 0 means "skip": show everything at once. */
export function pace(event: RoomEvent, speed: number, signal: AbortSignal): Promise<void> {
  const ms = speed ? (PACE[event.type] ?? 0) / speed : 0;
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener('abort', () => (clearTimeout(timer), resolve()), { once: true });
  });
}

export async function play(
  events: RoomEvent[],
  show: (event: RoomEvent) => void,
  { speed, signal }: { speed: () => number; signal: AbortSignal },
) {
  for (const event of events) {
    await pace(event, speed(), signal);
    if (signal.aborted) return;
    show(event);
  }
}
