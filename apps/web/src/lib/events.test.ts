import { describe, expect, it } from 'vitest';
import { outcome, recorder, serverName, type ScorecardEvent } from './events';

const card: ScorecardEvent = {
  type: 'scorecard',
  status: 'agreed',
  deal_price: 50000,
  share: 40,
  rounds: 4,
  blocked: 1,
  their_limit: 47000,
  limit_break: false,
};

describe('recordings', () => {
  it('names what produced them', () => {
    expect(recorder('scripted')).toBe('the free test model (no AI calls)');
    expect(recorder('claude-opus-5-6')).toBe('Claude');
    expect(recorder('gpt-oss-120b on Groq')).toBe('gpt-oss-120b on Groq');
  });

  it('names the model behind a live server', () => {
    expect(serverName('claude')).toBe('Claude');
    expect(serverName('groq')).toBe('a model on Groq');
    expect(serverName('scripted')).toBe('the free test model');
  });

  it('sums up a run, also one with no deal', () => {
    expect(outcome(card, '$')).toBe('deal at $500, 40% of the possible saving');
    expect(outcome({ ...card, status: 'no_deal', deal_price: null, share: null }, '$')).toBe('no deal');
  });
});
