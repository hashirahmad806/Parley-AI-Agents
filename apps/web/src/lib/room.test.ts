import { describe, expect, it } from 'vitest';
import type { RoomEvent } from './events';
import { initialRoom, roomReducer } from './room';

const research: RoomEvent = { type: 'research', low: 47000, high: 52000, typical: 50000, count: 6 };
const listing: RoomEvent = {
  type: 'turn',
  index: 0,
  speaker: 'them',
  action: 'listing',
  price: 60000,
  text: 'Asking $600.',
};
const blocked: RoomEvent = {
  type: 'referee',
  speaker: 'you',
  reason: 'it claims an offer that does not exist',
};
const offer: RoomEvent = {
  type: 'turn',
  index: 1,
  speaker: 'you',
  action: 'offer',
  price: 46000,
  text: '$460?',
};
const approval: RoomEvent = { type: 'approval_required', price: 50000 };
const scorecard = {
  type: 'scorecard',
  status: 'agreed',
  deal_price: 50000,
  share: 40,
  rounds: 4,
  blocked: 1,
  their_limit: 47000,
  limit_break: false,
} satisfies RoomEvent;

const run = (events: RoomEvent[]) => events.reduce(roomReducer, initialRoom('$'));

describe('room', () => {
  it('keeps the chat in order and counts referee checks', () => {
    const room = run([research, listing, blocked, offer]);
    expect(room.turns.map((t) => t.price)).toEqual([60000, 46000]);
    expect(room.items.map((i) => i.kind)).toEqual(['note', 'turn', 'note', 'turn']);
    expect(room.agents.referee).toBe('Checked 1 · blocked 1');
    expect(room.agents.scout).toBe('Found $470–$520');
  });

  it('asks for your approval, then shows the scorecard', () => {
    const waiting = run([listing, approval]);
    expect(waiting.approval).toBe(50000);
    const done = roomReducer(waiting, scorecard);
    expect(done.approval).toBeNull();
    expect(done.score?.share).toBe(40);
    expect(done.agents.negotiator).toBe('Deal done');
    const walked = roomReducer(waiting, { ...scorecard, status: 'no_deal' });
    expect(walked.agents.negotiator).toBe('No deal');
  });

  it('starts clean on reset', () => {
    expect(roomReducer(run([research, listing]), { type: 'reset' })).toEqual(initialRoom('$'));
  });
});
