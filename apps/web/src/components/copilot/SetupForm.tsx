import { useState, type ComponentProps } from 'react';
import type { NewDeal, NewPractice } from '../../lib/copilot';

export const field = 'mt-1 block w-full rounded-lg border border-line bg-card px-3 py-2 text-base text-ink';
export const cents = (value: string) => Math.round(Number(value) * 100);

type Other = 'paste' | 'chat' | 'ai';

interface Props {
  onStart: (deal: NewDeal) => void;
  onPractise: (practice: NewPractice) => void;
}

export function SetupForm({ onStart, onPractise }: Props) {
  const [side, setSide] = useState<NewDeal['side']>('buy');
  const [other, setOther] = useState<Other>('ai');
  const buying = side === 'buy';

  const submit: ComponentProps<'form'>['onSubmit'] = (e) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const text = (name: string) => String(form.get(name) ?? '').trim();
    const comparables = text('comparables')
      .split(/[\s;]+/)
      .map((value) => cents(value.replaceAll(',', '')))
      .filter((value) => value > 0);
    const item = {
      side,
      title: text('title'),
      listing_text: text('listing'),
      currency: text('currency') || '$',
      asking: cents(text('asking')),
      limit: cents(text('limit')),
      style: text('style') as NewDeal['style'],
      comparables,
    };
    if (other === 'ai') onPractise({ ...item, their_limit: cents(text('their_limit')) });
    else onStart({ ...item, channel: other, first_message: text('first_message') });
  };

  return (
    <form onSubmit={submit} className="card mt-4 grid gap-3 text-sm sm:grid-cols-2">
      <label className="sm:col-span-2">
        Who is on the other side?
        <select className={field} value={other} onChange={(e) => setOther(e.target.value as Other)}>
          <option value="ai">An AI, to try it out: agents do all the talking</option>
          <option value="chat">Someone I send a chat link: my agent answers by itself</option>
          <option value="paste">Someone elsewhere: I paste their replies</option>
        </select>
      </label>
      <label>
        I am
        <select className={field} value={side} onChange={(e) => setSide(e.target.value as NewDeal['side'])}>
          <option value="buy">buying</option>
          <option value="sell">selling</option>
        </select>
      </label>
      <label>
        What is it?
        <input className={field} name="title" placeholder="Used iPhone 13" required maxLength={100} />
      </label>
      <label className="sm:col-span-2">
        Paste the listing. Your agent claims only what is written here.
        <textarea className={field} name="listing" rows={4} maxLength={3000} />
      </label>
      <label>
        Currency
        <input className={field} name="currency" defaultValue="$" maxLength={4} list="currencies" />
        <datalist id="currencies">
          {['$', 'Rs', '€', '£', '₹', 'AED'].map((c) => (
            <option key={c} value={c} />
          ))}
        </datalist>
      </label>
      <label>
        {buying ? 'Their asking price' : 'Your asking price'}
        <input className={field} name="asking" type="number" min="1" step="any" required />
      </label>
      <label>
        {buying ? 'The most you will pay' : 'The least you will take'} <span className="pill">private</span>
        <input className={field} name="limit" type="number" min="1" step="any" required />
      </label>
      <label>
        Your style
        <select className={field} name="style" defaultValue="friendly">
          <option value="friendly">Friendly</option>
          <option value="steady">Steady</option>
          <option value="tough">Tough</option>
        </select>
      </label>
      <label className="sm:col-span-2">
        Similar prices you have seen (optional, separated by spaces)
        <input className={field} name="comparables" placeholder="470 500 520" />
      </label>
      {other === 'paste' && (
        <label className="sm:col-span-2">
          {buying ? 'Their message, if they already wrote (optional)' : "The buyer's message"}
          <textarea className={field} name="first_message" rows={2} maxLength={3000} required={!buying} />
        </label>
      )}
      {other === 'ai' && (
        <label className="sm:col-span-2">
          {buying ? "The seller's secret lowest price" : "The buyer's secret highest price"} (for this test)
          <input className={field} name="their_limit" type="number" min="1" step="any" required />
        </label>
      )}
      <button className="btn btn-solid sm:col-span-2">
        {other === 'ai'
          ? 'Start the negotiation'
          : other === 'chat'
            ? 'Create my chat link'
            : 'Write my first message'}
      </button>
    </form>
  );
}
