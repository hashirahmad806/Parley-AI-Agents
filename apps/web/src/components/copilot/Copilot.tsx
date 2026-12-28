import { serverName } from '../../lib/events';
import { DealScreen } from './DealScreen';
import { PracticeRoom } from './PracticeRoom';
import { SetupForm } from './SetupForm';
import { useDeal } from './useDeal';

export default function Copilot({ api }: { api: string }) {
  const { view, room, server, brains, error, start, practise, ...screen } = useDeal(api);

  if (server === 'checking') return <p className="card mt-4">Connecting to your server…</p>;
  if (server === 'down')
    return (
      <div className="card mt-4">
        <b>The co-pilot runs on your own computer for now.</b>
        <p className="mt-1 text-sm text-muted">Start the server (the README shows how), then reload.</p>
      </div>
    );
  return (
    <>
      <p className="mt-3">
        <span className="pill">messages written by {serverName(brains)}</span>
      </p>
      {error && (
        <p role="alert" className="mt-4 rounded-xl border border-them px-4 py-2 text-sm">
          {error}
        </p>
      )}
      {room ? (
        <PracticeRoom api={api} view={room} reset={screen.reset} />
      ) : view ? (
        <DealScreen view={view} {...screen} />
      ) : (
        <SetupForm onStart={(deal) => void start(deal)} onPractise={(practice) => void practise(practice)} />
      )}
    </>
  );
}
