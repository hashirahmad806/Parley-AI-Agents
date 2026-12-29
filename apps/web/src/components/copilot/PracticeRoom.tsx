import { useEffect, useReducer, useRef, useState } from 'react';
import type { RoomEvent, Style } from '../../lib/events';
import { rewindRoom, stream, type RoomView } from '../../lib/live';
import { money } from '../../lib/money';
import { pace } from '../../lib/player';
import { initialRoom, roomReducer } from '../../lib/room';
import { Chat } from '../room/Chat';
import { OfferChart } from '../room/OfferChart';
import { Scorecard } from '../room/Scorecard';
import { TeamPanel } from '../room/TeamPanel';
import type { Decision } from '../room/useRoom';

interface Props {
  api: string;
  view: RoomView;
  reset: () => void;
}

/** Your own item, agents on both sides: you watch, then approve. */
export function PracticeRoom({ api, view, reset }: Props) {
  const { scenario, limit, room_id } = view;
  const [room, dispatch] = useReducer(roomReducer, scenario.currency, initialRoom);
  const [error, setError] = useState<string | null>(null);
  const abort = useRef(new AbortController());
  const busy = useRef(false);
  const otherSide = scenario.your_side === 'buy' ? 'Seller' : 'Buyer';

  const paced = async (event: RoomEvent) => {
    await pace(event, 1, abort.current.signal);
    if (!abort.current.signal.aborted) dispatch(event);
  };
  const follow = async (path: string, body?: unknown) => {
    if (busy.current) return;
    busy.current = true;
    setError(null);
    try {
      await stream(`${api}/api/rooms/${room_id}/${path}`, paced, abort.current.signal, body);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      busy.current = false;
    }
  };
  useEffect(() => {
    abort.current = new AbortController();
    void follow('run');
    return () => abort.current.abort();
    // Runs once per room.
  }, []);

  const rewind = async () => {
    const earlier = await rewindRoom(api, room_id, { keep_turns: 2, style: 'tough' as Style });
    dispatch({ type: 'reset' });
    earlier.events.forEach(dispatch);
    await follow('run');
  };

  return (
    <>
      <header className="mt-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-3xl!">{scenario.title}</h2>
          <p className="font-mono text-xs">
            you are {scenario.your_side === 'buy' ? 'buying' : 'selling'} · asking price{' '}
            {money(scenario.listing, scenario.currency)} · your limit {money(limit, scenario.currency)}{' '}
            <span className="pill">private</span>
          </p>
        </div>
        <button className="btn" onClick={reset}>
          Start a new one
        </button>
      </header>
      {error && (
        <p role="alert" className="mt-3 rounded-xl border border-them px-4 py-2 text-sm">
          {error}{' '}
          <button className="btn" onClick={() => void follow('run')}>
            Try again
          </button>
        </p>
      )}
      <div className="mt-4 grid items-start gap-4 lg:grid-cols-[200px_1fr_360px]">
        <TeamPanel room={room} otherSide={otherSide} />
        <Chat room={room} live otherSide={otherSide} onDecide={(d: Decision) => void follow('decision', d)} />
        <div className="max-w-md lg:max-w-none">
          <OfferChart
            turns={room.turns}
            limit={limit}
            currency={scenario.currency}
            otherSide={otherSide}
            scale={{ include: [scenario.listing] }}
          />
        </div>
      </div>
      {room.score && (
        <Scorecard
          score={room.score}
          limit={limit}
          currency={scenario.currency}
          otherSide={otherSide}
          onAgain={reset}
          onRewind={() => void rewind()}
        />
      )}
    </>
  );
}
