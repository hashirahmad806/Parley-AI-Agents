/** The server's public events. Types come from the API schema (npm run types). */
import type { components } from './api-types';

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
  main: RoomEvent[];
  branch: { keep_turns: number; style: Style; events: RoomEvent[] };
}
