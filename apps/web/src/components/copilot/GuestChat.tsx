import { useEffect, useState, type ComponentProps } from 'react';
import type { ChatViewData } from '../../lib/copilot';
import { getChat, sayInChat } from '../../lib/live';
import { money } from '../../lib/money';
import { field } from './SetupForm';

const ENDING = {
  open: '',
  waiting_for_approval: 'Waiting for their confirmation…',
  agreed: 'Agreed.',
  closed: 'This negotiation has ended without a deal.',
};

/** The other side's page. It only ever sees the public conversation. */
export default function GuestChat({ api }: { api: string }) {
  const id = window.location.hash.slice(1);
  const [chat, setChat] = useState<ChatViewData | null>(null);
  const [message, setMessage] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const failed = (e: unknown) => setError(e instanceof Error ? e.message : String(e));

  useEffect(() => {
    if (api) getChat(api, id).then(setChat, failed);
  }, []);
  // After a yes, look again until it is confirmed.
  useEffect(() => {
    if (chat?.status !== 'waiting_for_approval') return;
    const timer = setInterval(() => void getChat(api, id).then(setChat, failed), 3000);
    return () => clearInterval(timer);
  }, [chat?.status]);

  const send: ComponentProps<'form'>['onSubmit'] = (e) => {
    e.preventDefault();
    setSending(true);
    setError(null);
    sayInChat(api, id, message)
      .then((latest) => (setChat(latest), setMessage('')), failed)
      .finally(() => setSending(false));
  };

  if (!api) return <p className="card">This chat needs the app’s server, which is not online yet.</p>;
  if (!chat) return <p className="card">{error ?? 'Opening the chat…'}</p>;
  return (
    <div className="space-y-3">
      <header>
        <h1 className="text-3xl!">{chat.title}</h1>
        <p className="text-sm text-muted">
          Asking {money(chat.asking, chat.currency)}
          {chat.listing_text && ` · ${chat.listing_text}`}
        </p>
        <p className="mt-2 rounded-lg border border-line bg-card px-3 py-2 text-xs">
          You are the {chat.your_role}. You are chatting with an AI agent negotiating for the{' '}
          {chat.your_role === 'seller' ? 'buyer' : 'seller'}. Nothing is final until they confirm.
        </p>
      </header>
      <div className="space-y-2" aria-live="polite">
        {chat.messages.map((m, i) => (
          <p
            key={i}
            className={`rounded-xl border border-l-4 border-line bg-card px-3 py-2 whitespace-pre-wrap ${m.sender === 'you' ? 'ml-8 border-l-you' : 'mr-8 border-l-them'}`}
          >
            {m.text}
          </p>
        ))}
        {sending && <p className="animate-pulse text-muted">The agent is writing…</p>}
      </div>
      {error && (
        <p role="alert" className="rounded-xl border border-them px-4 py-2 text-sm">
          {error}
        </p>
      )}
      {chat.status === 'open' ? (
        <form onSubmit={send} className="space-y-2">
          <textarea
            className={field}
            aria-label="Your message"
            placeholder="Your message"
            rows={2}
            maxLength={1000}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            required
          />
          <button className="btn btn-solid" disabled={sending}>
            Send
          </button>
        </form>
      ) : (
        <p className="card">
          {ENDING[chat.status]} {chat.price !== null && `Price: ${money(chat.price, chat.currency)}.`}
        </p>
      )}
    </div>
  );
}
