/** The co-pilot's screen, built from server events plus what you just did. */
import type { components } from './api-types';

type Schemas = components['schemas'];
export type DealEvent = Schemas['DealView']['events'][number];
export type DealViewData = Schemas['DealView'];
export type NewDealViewData = Schemas['NewDealView'];
export type NewDeal = Schemas['NewDeal'];
export type NewPractice = Schemas['NewPractice'];
export type ChatViewData = Schemas['ChatView'];
export type Answer = Schemas['Answer'];
export type DealAction = DealEvent | { type: 'sent' } | { type: 'failed' } | { type: 'reset' };

export interface DealState {
  turns: Schemas['TurnEvent'][];
  market: Schemas['ResearchEvent'] | null;
  notes: string[]; // warnings and blocked drafts since your last message
  draft: Schemas['DraftEvent'] | null;
  done: Schemas['DoneEvent'] | null;
  writing: boolean;
}

export const initialDeal: DealState = {
  turns: [],
  market: null,
  notes: [],
  draft: null,
  done: null,
  writing: false,
};

export function dealReducer(deal: DealState, action: DealAction): DealState {
  switch (action.type) {
    case 'reset':
      return initialDeal;
    case 'sent':
      return { ...deal, notes: [], writing: true };
    case 'failed':
      return { ...deal, writing: false };
    case 'status':
      return { ...deal, writing: true };
    case 'research':
      return { ...deal, market: action };
    case 'turn': {
      const turns = [...deal.turns];
      turns[action.index] = action;
      return { ...deal, turns, draft: null };
    }
    case 'referee':
      return { ...deal, notes: [...deal.notes, `The Referee blocked a draft: ${action.reason}.`] };
    case 'warning':
      return { ...deal, notes: [...deal.notes, action.text] };
    case 'draft':
      return { ...deal, draft: action, writing: false };
    case 'done':
      return { ...deal, done: action, draft: null, writing: false };
  }
}
