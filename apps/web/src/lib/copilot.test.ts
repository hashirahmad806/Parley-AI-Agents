import { describe, expect, it } from 'vitest';
import { dealReducer, initialDeal, unsent, type DealAction } from './copilot';
import { money } from './money';

const listing: DealAction = {
  type: 'turn',
  index: 0,
  speaker: 'them',
  action: 'listing',
  price: 60000,
  text: 'Asking $600.',
};
const draft: DealAction = {
  type: 'draft',
  action: 'offer',
  price: 46000,
  text: 'I can do $460.',
  why: 'Round 1',
};
const mine: DealAction = { ...listing, index: 1, speaker: 'you', action: 'offer', price: 46000 };
const run = (actions: DealAction[]) => actions.reduce(dealReducer, initialDeal);

describe('co-pilot screen', () => {
  it('keeps the chat in order and shows the newest draft', () => {
    const deal = run([listing, { type: 'status', agent: 'negotiator', text: 'Writing…' }, draft]);
    expect([deal.turns.length, deal.draft?.price, deal.writing]).toEqual([1, 46000, false]);
  });

  it('keeps a warning until you send your next message', () => {
    const warned = run([draft, { type: 'warning', text: 'past your limit' }, mine, draft]);
    expect(warned.notes).toEqual(['past your limit']);
    expect(dealReducer(warned, { type: 'sent' }).notes).toEqual([]);
  });

  it('ends with the result and no draft', () => {
    const done: DealAction = { type: 'done', status: 'agreed', price: 46000, saved: 14000, rounds: 1 };
    const deal = run([draft, done]);
    expect([deal.done?.price, deal.draft]).toEqual([46000, null]);
  });

  it('writes letter currencies with a space', () => {
    expect([money(4500000, 'Rs'), money(46000, '$')]).toEqual(['Rs 45,000', '$460']);
  });

  it('offers to try again after a run that failed, until you do', () => {
    const failed = run([{ type: 'sent' }, listing, { type: 'failed' }]);
    expect([failed.failed, failed.writing]).toEqual([true, false]);
    expect(dealReducer(failed, { type: 'sent' }).failed).toBe(false);
    expect(dealReducer(failed, draft).failed).toBe(false);
  });

  it('knows when your agent has not sent its first message', () => {
    expect([unsent(run([listing])), unsent(run([listing, mine]))]).toEqual([true, false]);
  });

  it('forgets a failed run once your agent’s message arrives', () => {
    const failed = run([listing, { type: 'failed' }]);
    expect([dealReducer(failed, listing).failed, dealReducer(failed, mine).failed]).toEqual([true, false]);
  });
});
