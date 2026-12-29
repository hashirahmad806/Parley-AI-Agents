import { useState } from 'react';
import { unsent, type Answer, type DealState, type DealViewData } from '../../lib/copilot';
import { money } from '../../lib/money';
import { withBase } from '../../lib/site';
import { OfferChart } from '../room/OfferChart';
import { cents, field } from './SetupForm';

interface Props {
  view: DealViewData;
  deal: DealState;
  answer: (body: Answer) => Promise<void>;
  retry: () => Promise<void>;
  reset: () => void;
}

export function DealScreen({ view, deal, answer, retry, reset }: Props) {
  const { setup } = view;
  const say = (value: number) => money(value, setup.currency);
  const chat = setup.channel === 'chat';
  const waiting = view.status === 'awaiting_approval' && !deal.done;
  // The last run stopped early, or a chat's first message never went out.
  const stalled = deal.failed || (chat && unsent(deal));
  const otherSide = setup.side === 'buy' ? 'Seller' : 'Buyer';
  const bubble = (mine: boolean) =>
    `rounded-xl border border-l-4 border-line bg-card px-3 py-2 ${mine ? 'ml-8 border-l-you' : 'mr-8 border-l-them'}`;
  // The chart marks the deal once you have agreed it.
  const agreed = deal.done?.price;
  const offers = agreed
    ? [...deal.turns, { speaker: 'you' as const, action: 'accept', price: agreed }]
    : deal.turns;

  return (
    <>
      <header className="mt-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-3xl!">{setup.title}</h2>
          <p className="font-mono text-xs">
            you are {setup.side === 'buy' ? 'buying' : 'selling'} · asking price {say(setup.asking)} · your
            limit {say(setup.limit)} <span className="pill">private</span>
          </p>
        </div>
        <button className="btn" onClick={reset}>
          Start a new one
        </button>
      </header>

      <div className="mt-4 grid items-start gap-4 lg:grid-cols-[1fr_360px]">
        <div className="min-w-0 space-y-2" aria-live="polite">
          {deal.turns.map((turn) => (
            <div key={turn.index} className={bubble(turn.speaker === 'you')}>
              <small className="block text-[11px] font-semibold text-muted">
                {turn.speaker === 'you' ? 'You' : otherSide}
              </small>
              <span className="whitespace-pre-wrap">{turn.text}</span>
            </div>
          ))}
          {deal.notes.map((note) => (
            <p key={note} className="rounded-lg border border-dashed border-muted px-2 py-1.5 text-xs">
              {note}
            </p>
          ))}
          {deal.writing && <p className="animate-pulse text-muted">Writing…</p>}
          {chat && !deal.done && <ShareCard dealId={view.deal_id} waiting={waiting} />}
          {waiting && view.price !== null && (
            <div className="card border-deal!">
              <b>Agreed at {say(view.price)}. Approve it?</b>
              <div className="mt-2.5 flex flex-wrap gap-2.5">
                <button
                  className="btn btn-ok"
                  onClick={() => void answer({ action: 'agree', price: view.price })}
                >
                  Approve
                </button>
                <button className="btn" onClick={() => void answer({ action: 'walk' })}>
                  Walk away
                </button>
              </div>
            </div>
          )}
          {chat && !deal.done && !waiting && !stalled && (
            <button className="btn" onClick={() => void answer({ action: 'walk' })}>
              Stop and walk away
            </button>
          )}
          {!chat && deal.draft && !deal.writing && (
            <DraftCard
              key={`${deal.turns.length}-${deal.draft.text}`}
              draft={deal.draft}
              currency={setup.currency}
              answer={answer}
            />
          )}
          {!deal.draft && !deal.done && !deal.writing && (stalled || !chat) && (
            <button className="btn" onClick={() => void retry()}>
              {stalled ? 'Try again' : 'Write my draft again'}
            </button>
          )}
          {deal.done && (
            <div className="card border-deal!">
              {deal.done.price === null ? (
                <b>No deal. Nothing went past your limit.</b>
              ) : (
                <>
                  <b>Agreed at {say(deal.done.price)}.</b>
                  <p className="text-sm">
                    {say(Math.abs(deal.done.saved!))}{' '}
                    {setup.side === 'sell'
                      ? 'above your lowest price'
                      : deal.done.saved! >= 0
                        ? 'under their asking price'
                        : 'over their asking price'}
                    .
                  </p>
                </>
              )}
            </div>
          )}
        </div>
        <aside className="max-w-md space-y-3 lg:max-w-none">
          <OfferChart
            turns={offers}
            limit={setup.limit}
            currency={setup.currency}
            otherSide={otherSide}
            scale={{ include: [setup.asking] }}
          />
          {deal.market && (
            <p className="text-xs text-muted">
              Similar ones: {say(deal.market.low)} to {say(deal.market.high)}.
            </p>
          )}
        </aside>
      </div>
    </>
  );
}

/** The link you send: the other side types there, and your agent answers by itself. */
function ShareCard({ dealId, waiting }: { dealId: string; waiting: boolean }) {
  const [copied, setCopied] = useState(false);
  const link = `${window.location.origin}${withBase('/chat')}#${dealId}`;
  return (
    <div className="card space-y-2 border-you! text-sm">
      <p>
        <b>Send this link to the other side.</b> Your agent answers them by itself.
      </p>
      <p className="font-mono text-xs break-all">{link}</p>
      <div className="flex flex-wrap items-center gap-2.5">
        <button
          className="btn btn-solid"
          onClick={() => void navigator.clipboard.writeText(link).then(() => setCopied(true))}
        >
          {copied ? 'Copied' : 'Copy link'}
        </button>
        <a className="btn" href={link} target="_blank" rel="noreferrer">
          Open it
        </a>
        <span className="text-xs text-muted">
          {waiting ? 'Waiting for your approval.' : 'Waiting for their message…'}
        </span>
      </div>
    </div>
  );
}

interface DraftProps {
  draft: NonNullable<DealState['draft']>;
  currency: string;
  answer: (body: Answer) => Promise<void>;
}

/** Your next message: change it, copy it, send it, then tell Parley what came back. */
function DraftCard({ draft, currency, answer }: DraftProps) {
  const [text, setText] = useState(draft.text);
  const [reply, setReply] = useState('');
  const [theirs, setTheirs] = useState('');
  // Filled in only when this draft accepts a price; an offer of yours is not agreed yet.
  const [agreed, setAgreed] = useState(draft.action === 'accept' ? String(draft.price! / 100) : '');
  const [copied, setCopied] = useState(false);

  const copy = () => navigator.clipboard.writeText(text).then(() => setCopied(true));

  return (
    <div className="card space-y-3 border-you! text-sm">
      <p>
        <b>Your next message</b> <span className="pill">checked by the Referee</span>
      </p>
      <textarea
        className={field}
        aria-label="Your next message"
        rows={3}
        value={text}
        onChange={(e) => (setText(e.target.value), setCopied(false))}
      />
      <p className="text-xs text-muted">Why: {draft.why}</p>
      <button className="btn btn-solid" onClick={() => void copy()}>
        {copied ? 'Copied' : 'Copy message'}
      </button>

      <form
        className="space-y-2 border-t border-line pt-3"
        onSubmit={(e) => {
          e.preventDefault();
          const their_price = theirs ? cents(theirs) : null;
          void answer({ action: 'reply', reply, sent: text, their_price });
        }}
      >
        <label className="block">
          Send it, then paste their reply
          <textarea
            className={field}
            rows={2}
            value={reply}
            onChange={(e) => setReply(e.target.value)}
            required
          />
        </label>
        <label className="block">
          Their price in {currency}, if the reply is unclear (optional)
          <input
            className={field}
            type="number"
            min="1"
            step="any"
            value={theirs}
            onChange={(e) => setTheirs(e.target.value)}
          />
        </label>
        <button className="btn">Write my next message</button>
      </form>

      <form
        className="flex flex-wrap items-end gap-2 border-t border-line pt-3"
        onSubmit={(e) => {
          e.preventDefault();
          void answer({ action: 'agree', price: cents(agreed) });
        }}
      >
        <label>
          Agreed price
          <input
            className={`${field} w-32!`}
            type="number"
            min="1"
            step="any"
            value={agreed}
            onChange={(e) => setAgreed(e.target.value)}
            required
          />
        </label>
        <button className="btn btn-ok">We agreed</button>
        <button className="btn" type="button" onClick={() => void answer({ action: 'walk' })}>
          Walk away
        </button>
      </form>
    </div>
  );
}
