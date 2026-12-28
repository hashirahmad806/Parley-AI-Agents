/** What the negotiation room shows, built only from server events (live or recorded). */
import type { ResearchEvent, RoomEvent, ScorecardEvent, TurnEvent } from './events';
import { money } from './money';

export type Agent = 'scout' | 'negotiator' | 'referee' | 'opponent';
export type ChatItem = { kind: 'turn'; turn: TurnEvent } | { kind: 'note'; text: string };

export interface RoomState {
  currency: string;
  items: ChatItem[];
  turns: TurnEvent[];
  agents: Record<Agent, string>;
  active: Agent | null;
  checked: number;
  blocked: number;
  market: ResearchEvent | null;
  approval: number | null;
  score: ScorecardEvent | null;
}

export const initialRoom = (currency: string): RoomState => ({
  currency,
  items: [],
  turns: [],
  agents: { scout: 'Ready', negotiator: 'Waiting', referee: 'Ready', opponent: 'Limit hidden' },
  active: null,
  checked: 0,
  blocked: 0,
  market: null,
  approval: null,
  score: null,
});

export function roomReducer(room: RoomState, event: RoomEvent | { type: 'reset' }): RoomState {
  const say = (cents: number) => money(cents, room.currency);
  const note = (text: string): ChatItem[] => [...room.items, { kind: 'note', text }];
  const agent = (name: Agent, text: string) => ({ ...room.agents, [name]: text });

  switch (event.type) {
    case 'reset':
      return initialRoom(room.currency);
    case 'status':
      return { ...room, active: event.agent, agents: agent(event.agent, event.text) };
    case 'research': {
      const range = `${say(event.low)}–${say(event.high)}`;
      return {
        ...room,
        market: event,
        agents: agent('scout', `Found ${range}`),
        items: note(`Scout found ${event.count} similar listings: ${range}`),
      };
    }
    case 'turn': {
      const speaker: Agent = event.speaker === 'you' ? 'negotiator' : 'opponent';
      const checked = room.checked + (event.action === 'listing' ? 0 : 1);
      const label =
        event.action === 'walk'
          ? 'Walked away'
          : event.action === 'accept'
            ? 'Accepted'
            : `${event.action === 'listing' ? 'Asking' : 'Offered'} ${say(event.price!)}`;
      return {
        ...room,
        checked,
        approval: null,
        active: null,
        turns: [...room.turns, event],
        items: [...room.items, { kind: 'turn', turn: event }],
        agents: { ...agent(speaker, label), referee: `Checked ${checked} · blocked ${room.blocked}` },
      };
    }
    case 'referee': {
      const blocked = room.blocked + 1;
      const whose = event.speaker === 'you' ? 'your draft' : 'their draft';
      return {
        ...room,
        blocked,
        active: 'referee',
        agents: agent('referee', `Blocked ${blocked}`),
        items: note(`✕ Referee blocked ${whose}: ${event.reason}`),
      };
    }
    case 'approval_required':
      return {
        ...room,
        approval: event.price,
        active: 'negotiator',
        agents: agent('negotiator', 'Waiting for your OK'),
      };
    case 'scorecard': {
      const outcome = event.status === 'agreed' ? 'Deal done' : 'No deal';
      return { ...room, score: event, approval: null, active: null, agents: agent('negotiator', outcome) };
    }
  }
}
