import type { Agent, RoomState } from '../../lib/room';

export function TeamPanel({ room, otherSide }: { room: RoomState; otherSide: string }) {
  const names: [Agent, string][] = [
    ['scout', 'Scout'],
    ['negotiator', 'Negotiator'],
    ['referee', 'Referee'],
    ['opponent', otherSide],
  ];
  return (
    <aside className="grid grid-cols-2 gap-2 lg:block lg:space-y-2.5">
      {names.map(([agent, name]) => (
        <div
          key={agent}
          className={`rounded-xl border bg-card px-3 py-2.5 text-[13px] text-muted transition ${
            room.active === agent ? 'border-you shadow-lg lg:-translate-y-0.5 lg:scale-[1.03]' : 'border-line'
          }`}
        >
          <b className="block text-sm text-ink">{name}</b>
          {room.agents[agent]}
        </div>
      ))}
    </aside>
  );
}
