import { useEffect, useReducer, useRef, useState } from 'react';
import type { Replay, RoomEvent, ScorecardEvent, Style } from '../../lib/events';
import { createRoom, health, rewindRoom, stream } from '../../lib/live';
import { pace, play } from '../../lib/player';
import { initialRoom, roomReducer } from '../../lib/room';

export type Decision = { action: 'approve' | 'walk' } | { action: 'counter'; price: number };

/** Drives one room, from the recording or from the live server. Both feed the same reducer. */
export function useRoom(replay: Replay, api: string) {
  const [room, dispatch] = useReducer(roomReducer, replay.scenario.currency, initialRoom);
  const [live, setLive] = useState(false);
  const [server, setServer] = useState<string | null>(null); // which brains, if the server is up
  const [error, setError] = useState<string | null>(null);
  const abort = useRef(new AbortController());
  const afterApproval = useRef<RoomEvent[]>([]);
  const speed = useRef(1);
  const roomId = useRef('');
  const deciding = useRef(false);

  const fresh = (isLive: boolean) => {
    abort.current.abort();
    abort.current = new AbortController();
    setLive(isLive);
    setError(null);
    dispatch({ type: 'reset' });
    return abort.current.signal;
  };
  const report = (e: unknown) => {
    if (e instanceof Error && e.name !== 'AbortError') setError(e.message);
  };

  // Recorded runs stop at the approval and keep the rest for your answer.
  const show = (events: RoomEvent[], signal: AbortSignal) => {
    const stop = events.findIndex((e) => e.type === 'approval_required') + 1 || events.length;
    afterApproval.current = events.slice(stop);
    return play(events.slice(0, stop), dispatch, { signal, speed: () => speed.current });
  };
  const paced = (signal: AbortSignal) => async (event: RoomEvent) => {
    await pace(event, speed.current, signal);
    if (!signal.aborted) dispatch(event);
  };

  const replayMain = () => show(replay.main, fresh(false));

  const replayBranch = () => {
    const signal = fresh(false);
    let turns = 0;
    const cut = replay.main.findIndex((e) => e.type === 'turn' && ++turns === replay.branch.keep_turns);
    replay.main.slice(0, cut + 1).forEach(dispatch);
    return show(replay.branch.events, signal);
  };

  // Picks a live run up where it stopped, after an error or a connection cut short.
  const resume = async () => {
    const signal = abort.current.signal;
    setError(null);
    try {
      await stream(`${api}/api/rooms/${roomId.current}/run`, paced(signal), signal);
    } catch (e) {
      report(e);
    }
  };

  const startLive = async (limit: number, style: Style) => {
    const signal = fresh(true);
    roomId.current = '';
    try {
      const view = await createRoom(api, { scenario_id: replay.scenario.id, limit, style });
      roomId.current = view.room_id;
      await stream(`${api}/api/rooms/${roomId.current}/run`, paced(signal), signal);
    } catch (e) {
      report(e);
    }
  };

  const decide = async (decision: Decision) => {
    const signal = abort.current.signal;
    setError(null);
    if (live) {
      if (deciding.current) return; // a double click must not send two decisions
      deciding.current = true;
      try {
        await stream(`${api}/api/rooms/${roomId.current}/decision`, paced(signal), signal, decision);
      } catch (e) {
        report(e);
      } finally {
        deciding.current = false;
      }
      return;
    }
    if (decision.action === 'approve')
      return play(afterApproval.current, dispatch, { signal, speed: () => speed.current });
    const card = afterApproval.current.find((e): e is ScorecardEvent => e.type === 'scorecard')!;
    dispatch({ ...card, status: 'no_deal', deal_price: null, share: null });
  };

  const rewind = async () => {
    if (!live) return replayBranch();
    const signal = fresh(true);
    try {
      const view = await rewindRoom(api, roomId.current, {
        keep_turns: replay.branch.keep_turns,
        style: replay.branch.style,
      });
      view.events.forEach(dispatch);
      await stream(`${api}/api/rooms/${roomId.current}/run`, paced(signal), signal);
    } catch (e) {
      report(e);
    }
  };

  useEffect(() => {
    void replayMain();
    // No server address means a recording-only site, so there is nothing to ask.
    if (api)
      health(api).then(
        (h) => setServer(h.brains),
        () => setServer(null),
      );
    return () => abort.current.abort();
    // Runs once per scenario: the parent remounts this component when the scenario changes.
  }, []);

  return {
    room,
    live,
    server,
    error,
    speed,
    replayMain,
    startLive,
    decide,
    rewind,
    resume: live && roomId.current ? resume : null,
  };
}
