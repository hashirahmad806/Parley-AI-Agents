import { useEffect, useReducer, useRef, useState } from 'react';
import { dealReducer, initialDeal } from '../../lib/copilot';
import type { Answer, DealEvent, NewDeal, NewPractice, DealViewData } from '../../lib/copilot';
import { createDeal, createPractice, dealKey, getDeal, health, stream } from '../../lib/live';
import type { RoomView } from '../../lib/live';

const SAVED = 'parley.deal'; // the open negotiation survives a reload
interface Saved {
  id: string;
  key: string;
}

const readSaved = (): Saved | null => {
  try {
    const saved = JSON.parse(localStorage.getItem(SAVED) ?? 'null') as Saved | null;
    return saved?.id && saved.key ? saved : null;
  } catch {
    return null;
  }
};

/** Your negotiation on your server: a deal (pasted or chat link), or a practice room with an AI. */
export function useDeal(api: string) {
  const [deal, dispatch] = useReducer(dealReducer, initialDeal);
  const [view, setView] = useState<DealViewData | null>(null);
  const [room, setRoom] = useState<RoomView | null>(null);
  const [saved, setSaved] = useState<Saved | null>(null);
  const [server, setServer] = useState<'checking' | 'up' | 'down'>(api ? 'checking' : 'down');
  const [brains, setBrains] = useState(''); // which model writes on your server
  const [error, setError] = useState<string | null>(null);
  const busy = useRef(false);

  const run = async (work: () => Promise<void>) => {
    if (busy.current) return; // a double click must not send two answers
    busy.current = true;
    setError(null);
    try {
      await work();
    } catch (e) {
      dispatch({ type: 'failed' });
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      busy.current = false;
    }
  };

  const load = async (open: Saved) => {
    const latest = await getDeal(api, open.id, open.key);
    setSaved(open);
    setView(latest);
    latest.events.forEach(dispatch);
  };

  const follow = async (path: string, open: Saved, body?: unknown) => {
    const url = `${api}/api/deals/${open.id}/${path}`;
    await stream<DealEvent>(url, dispatch, new AbortController().signal, body, dealKey(open.key));
    await load(open); // the status and price live in the view
  };

  useEffect(() => {
    if (!api) return;
    health(api).then(
      (h) => (setBrains(h.brains), setServer('up')),
      () => setServer('down'),
    );
    const open = readSaved();
    if (open)
      load(open).catch((e: Error) => {
        if (e.message === 'No such deal.') localStorage.removeItem(SAVED);
      });
    // Runs once: the server address never changes while the page is open.
  }, []);

  // In a chat link the other side writes while you watch, so look again every few seconds.
  const watching = view?.setup.channel === 'chat' && !deal.done && saved;
  useEffect(() => {
    if (!watching) return;
    const timer = setInterval(() => {
      if (!busy.current) load(saved).catch(() => {});
    }, 3000);
    return () => clearInterval(timer);
  }, [watching && saved.id]);

  const start = (setup: NewDeal) =>
    run(async () => {
      const created = await createDeal(api, setup);
      const open = { id: created.deal_id, key: created.key };
      localStorage.setItem(SAVED, JSON.stringify(open));
      dispatch({ type: 'reset' });
      dispatch({ type: 'sent' });
      setSaved(open);
      setView(created);
      await follow('run', open);
    });

  const practise = (practice: NewPractice) => run(async () => setRoom(await createPractice(api, practice)));

  const answer = (body: Answer) =>
    run(async () => {
      dispatch({ type: 'sent' });
      await follow('answer', saved!, body);
    });

  const retry = () =>
    run(async () => {
      dispatch({ type: 'sent' });
      await follow('run', saved!);
    });

  const reset = () => {
    localStorage.removeItem(SAVED);
    dispatch({ type: 'reset' });
    setSaved(null);
    setView(null);
    setRoom(null);
    setError(null);
  };

  return { deal, view, room, server, brains, error, start, practise, answer, retry, reset };
}
