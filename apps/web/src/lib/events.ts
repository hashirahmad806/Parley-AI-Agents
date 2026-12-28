/** The server's public events. Types come from the API schema (npm run types). */
import type { components } from './api-types';
import { money } from './money';

type Schemas = components['schemas'];

export type RoomEvent = Schemas['RoomView']['events'][number];
export type TurnEvent = Schemas['TurnEvent'];
export type ResearchEvent = Schemas['ResearchEvent'];
export type ScorecardEvent = Schemas['ScorecardEvent'];
export type Scenario = Schemas['ScenarioView'];
export type Style = Schemas['NewRoom']['style'];
export type Speaker = TurnEvent['speaker'];

/** A negotiation recorded from the real graph, with its rewound branch. */
export interface Replay {
  scenario: Scenario;
  limit: number;
  style: Style;
  recorded_with: string; // a model id, or "scripted"
  main: RoomEvent[];
  branch: { keep_turns: number; style: Style; events: RoomEvent[] };
}

/** Names what produced a recording, so a page never claims more than it shows. */
export const recorder = (recordedWith: string) => {
  if (recordedWith === 'scripted') return 'the free test model (no AI calls)';
  return recordedWith.startsWith('claude') ? 'Claude' : recordedWith;
};

/** The same for a live server, which reports which brains it runs. */
export const serverName = (brains: string) =>
  ({ claude: 'Claude', groq: 'a model on Groq' })[brains] ?? 'the free test model';

/** One line for how a run ended. A real model can also walk away. */
export const outcome = (card: ScorecardEvent, currency: string) =>
  card.deal_price === null
    ? 'no deal'
    : `deal at ${money(card.deal_price, currency)}, ${card.share}% of the possible saving`;
