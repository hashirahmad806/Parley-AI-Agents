import { useState, type ComponentProps } from 'react';
import { recorder, serverName, type Replay, type RoomEvent, type Style } from '../../lib/events';
import { money } from '../../lib/money';
import { Chat } from './Chat';
import { OfferChart } from './OfferChart';
import { Scorecard } from './Scorecard';
import { TeamPanel } from './TeamPanel';
import { useRoom } from './useRoom';

const OTHER_SIDE: Record<string, string> = { laptop: 'Seller', rent: 'Landlord', freelance: 'Client' };
const prices = (events: RoomEvent[]) =>
  events.flatMap((e) => (e.type === 'turn' && e.price !== null ? [e.price] : []));

interface Props {
  replays: Record<string, Replay>;
  api: string;
}

export default function Room({ replays, api }: Props) {
  const [id, setId] = useState('laptop');
  return (
    <div className="wrap pt-24 pb-16">
      <div className="flex flex-wrap gap-2" role="group" aria-label="Scenario">
        {Object.values(replays).map(({ scenario }) => (
          <button
            key={scenario.id}
            className={`btn ${scenario.id === id ? 'btn-solid' : ''}`}
            aria-pressed={scenario.id === id}
            onClick={() => setId(scenario.id)}
          >
            {scenario.title}
          </button>
        ))}
      </div>
      <Negotiation key={id} replay={replays[id]!} api={api} />
    </div>
  );
}

function Negotiation({ replay, api }: { replay: Replay; api: string }) {
  const { scenario } = replay;
  const otherSide = OTHER_SIDE[scenario.id] ?? 'Other side';
  const say = (cents: number) => money(cents, scenario.currency);
  const { room, live, server, error, speed, replayMain, startLive, decide, rewind, resume } = useRoom(
    replay,
    api,
  );
  const [fast, setFast] = useState(false);
  const [limit, setLimit] = useState(String(replay.limit / 100));
  const [style, setStyle] = useState<Style>('friendly');
  const [liveLimit, setLiveLimit] = useState(replay.limit);
  const activeLimit = live ? liveLimit : replay.limit;

  const start: ComponentProps<'form'>['onSubmit'] = (e) => {
    e.preventDefault();
    const cents = Math.round(Number(limit) * 100);
    setLiveLimit(cents);
    void startLive(cents, style);
  };

  // Recorded runs keep fixed axes, so the branch compares fairly; live runs let the chart grow.
  const [main, branch] = [prices(replay.main), prices(replay.branch.events)];
  const scale = live
    ? { include: [scenario.listing] }
    : {
        slots: Math.max(main.length, replay.branch.keep_turns + branch.length),
        include: [...main, ...branch],
      };

  return (
    <>
      <header className="mt-5 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-3xl!">{scenario.title}</h2>
          <p className="font-mono text-xs">
            you are {scenario.your_side === 'buy' ? 'buying' : 'selling'} · asking price{' '}
            {say(scenario.listing)}
            {scenario.unit} · your limit {say(activeLimit)} <span className="pill">private</span>
          </p>
        </div>
        <div className="flex gap-2">
          <button className="btn btn-solid" onClick={() => void replayMain()}>
            ▶ Replay
          </button>
          <button
            className="btn"
            onClick={() => {
              setFast(!fast);
              speed.current = fast ? 1 : 2;
            }}
          >
            Speed {fast ? '2×' : '1×'}
          </button>
          <button className="btn" onClick={() => (speed.current = 0)}>
            Skip
          </button>
        </div>
      </header>

      {server && (
        <form onSubmit={start} className="card mt-4 flex flex-wrap items-end gap-3 py-3">
          <label className="text-xs text-muted">
            Your limit ({scenario.currency})
            <input
              className="mt-1 block w-28 rounded-lg border border-line px-3 py-1.5 text-sm text-ink"
              type="number"
              min="1"
              step="any"
              value={limit}
              onChange={(e) => setLimit(e.target.value)}
              required
            />
          </label>
          <label className="text-xs text-muted">
            Your style
            <select
              className="mt-1 block rounded-lg border border-line px-3 py-1.5 text-sm text-ink"
              value={style ?? 'friendly'}
              onChange={(e) => setStyle(e.target.value as Style)}
            >
              <option value="friendly">Friendly</option>
              <option value="steady">Steady</option>
              <option value="tough">Tough</option>
            </select>
          </label>
          <button className="btn btn-solid">Negotiate live</button>
          <span className="pill">server: {serverName(server)}</span>
        </form>
      )}

      {error && (
        <p role="alert" className="mt-3 rounded-xl border border-them px-4 py-2 text-sm">
          {error}{' '}
          {resume && (
            <button className="btn" onClick={() => void resume()}>
              Try again
            </button>
          )}
        </p>
      )}

      <div className="mt-4 grid items-start gap-4 lg:grid-cols-[200px_1fr_360px]">
        <TeamPanel room={room} otherSide={otherSide} />
        <Chat room={room} live={live} otherSide={otherSide} onDecide={(d) => void decide(d)} />
        <OfferChart
          turns={room.turns}
          limit={activeLimit}
          currency={scenario.currency}
          otherSide={otherSide}
          scale={scale}
        />
      </div>

      {room.score && (
        <Scorecard
          score={room.score}
          limit={activeLimit}
          currency={scenario.currency}
          otherSide={otherSide}
          onAgain={() => void replayMain()}
          onRewind={() => void rewind()}
        />
      )}

      <p className="mt-3 text-xs text-muted">
        {live
          ? `Live negotiation on your server, using ${serverName(server ?? '')}.`
          : `A recording of the real agent graph, run with ${recorder(replay.recorded_with)}.`}
      </p>
    </>
  );
}
