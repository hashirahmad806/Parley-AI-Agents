import { useGSAP } from '@gsap/react';
import { useRef } from 'react';
import type { ScorecardEvent } from '../../lib/events';
import { money } from '../../lib/money';
import { calm, gsap } from '../../lib/motion';

interface Props {
  score: ScorecardEvent;
  limit: number;
  currency: string;
  otherSide: string;
  onAgain: () => void;
  onRewind: () => void;
}

export function Scorecard({ score, limit, currency, otherSide, onAgain, onRewind }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const share = useRef<HTMLParagraphElement>(null);
  const say = (cents: number) => money(cents, currency);
  const deal = score.deal_price;

  useGSAP(
    () => {
      const still = calm();
      gsap.from(box.current, {
        rotateX: -70,
        autoAlpha: 0,
        transformPerspective: 900,
        transformOrigin: '50% 0',
        duration: still ? 0 : 0.9,
        ease: 'power3.out',
      });
      if (score.share === null || !share.current) return;
      const counter = { value: still ? score.share : 0 };
      share.current.textContent = `${counter.value}%`;
      gsap.to(counter, {
        value: score.share,
        duration: still ? 0 : 1.2,
        onUpdate: () => (share.current!.textContent = `${Math.round(counter.value)}%`),
      });
      box.current!.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'nearest' });
    },
    { dependencies: [score] },
  );

  const facts: [string, string][] =
    deal === null
      ? []
      : [
          ['Deal price', say(deal)],
          ['Better than your limit by', say(Math.abs(limit - deal))],
          ['Your offers', String(score.rounds)],
          ['Limit breaks', score.limit_break ? 'Yes' : '0'],
          ['Drafts blocked', String(score.blocked)],
          [`${otherSide}'s limit`, say(score.their_limit)],
        ];

  return (
    <div ref={box} className="card mt-4">
      {deal === null ? (
        <>
          <h3>No deal</h3>
          <p>
            Nobody went past their limit. {otherSide}'s limit was {say(score.their_limit)}.
          </p>
        </>
      ) : (
        <>
          {score.share !== null && <p ref={share} className="text-7xl leading-none font-semibold" />}
          <p className="mt-1">of the gap between both limits went to you.</p>
          <dl className="mt-4 flex flex-wrap gap-x-9 gap-y-3">
            {facts.map(([label, value]) => (
              <div key={label}>
                <dt className="text-xs text-muted">{label}</dt>
                <dd className="text-2xl font-semibold">{value}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
      <div className="mt-5 flex flex-wrap gap-2.5">
        <button className="btn btn-solid" onClick={onRewind}>
          Rewind and be tougher
        </button>
        <button className="btn" onClick={onAgain}>
          Play again
        </button>
      </div>
    </div>
  );
}
