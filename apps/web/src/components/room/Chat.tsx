import { useGSAP } from '@gsap/react';
import { useEffect, useRef, useState } from 'react';
import { calm, gsap } from '../../lib/motion';
import { money } from '../../lib/money';
import type { RoomState } from '../../lib/room';
import type { Decision } from './useRoom';

interface Props {
  room: RoomState;
  live: boolean;
  otherSide: string;
  onDecide: (decision: Decision) => void;
}

export function Chat({ room, live, otherSide, onDecide }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [counter, setCounter] = useState('');
  const writing =
    (room.active === 'negotiator' || room.active === 'opponent') && room.agents[room.active] === 'Writing…';

  useEffect(() => {
    box.current?.scrollTo({ top: box.current.scrollHeight, behavior: calm() ? 'auto' : 'smooth' });
  }, [room.items.length, room.approval, writing]);

  useGSAP(
    () => {
      if (!calm() && room.items.length)
        gsap.from(box.current!.querySelector('[data-item]:last-of-type'), {
          y: 16,
          rotateX: -25,
          transformPerspective: 600,
          autoAlpha: 0,
          duration: 0.4,
        });
    },
    { dependencies: [room.items.length], scope: box },
  );

  const bubble = (mine: boolean) =>
    `rounded-xl border border-l-4 border-line px-3 py-2 ${mine ? 'ml-10 border-l-you' : 'mr-10 border-l-them'}`;

  return (
    <div ref={box} className="card h-[470px] space-y-2 overflow-y-auto p-4" aria-live="polite">
      {room.items.map((item, i) =>
        item.kind === 'note' ? (
          <p
            key={i}
            data-item
            className="rounded-lg border border-dashed border-muted px-2 py-1.5 text-center font-mono text-xs"
          >
            {item.text}
          </p>
        ) : (
          <div key={i} data-item className={bubble(item.turn.speaker === 'you')}>
            <small className="block text-[11px] font-semibold text-muted">
              {item.turn.speaker === 'you' ? 'Your agent' : otherSide}
            </small>
            {item.turn.text}
          </div>
        ),
      )}
      {writing && <div className={`${bubble(room.active === 'negotiator')} animate-pulse text-muted`}>…</div>}
      {room.approval !== null && (
        <div className="rounded-xl border-2 border-deal p-3">
          <b>Deal at {money(room.approval, room.currency)}. Approve it?</b>
          <div className="mt-2.5 flex flex-wrap gap-2.5">
            <button className="btn btn-ok" onClick={() => onDecide({ action: 'approve' })}>
              Approve
            </button>
            <button className="btn" onClick={() => onDecide({ action: 'walk' })}>
              Walk away
            </button>
            {live ? (
              <form
                className="flex gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  onDecide({ action: 'counter', price: Math.round(Number(counter) * 100) });
                }}
              >
                <input
                  className="w-24 rounded-xl border border-line px-3"
                  type="number"
                  min="1"
                  step="any"
                  aria-label="Your counter offer"
                  placeholder="Price"
                  value={counter}
                  onChange={(e) => setCounter(e.target.value)}
                  required
                />
                <button className="btn">Counter</button>
              </form>
            ) : (
              <span className="self-center text-xs text-muted">
                Counter offers work in a live negotiation.
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
