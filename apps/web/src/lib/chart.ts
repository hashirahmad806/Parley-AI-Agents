/** The price chart as plain geometry, shared by the SVG charts and the 3D hero. */
import type { Speaker } from './events';

export interface PricedTurn {
  speaker: Speaker;
  action: string;
  price: number | null;
}

export interface Corner {
  i: number;
  price: number;
}

export const CHART = { width: 360, height: 200, left: 44, right: 12, top: 12, bottom: 18 };

const otherSide = (speaker: Speaker): Speaker => (speaker === 'you' ? 'them' : 'you');
const priced = (turns: PricedTurn[]) =>
  turns.filter((t): t is PricedTurn & { price: number } => t.price !== null);

/** Each side holds its price until its next offer, then steps. An accept joins the two lines. */
export function stepCorners(turns: PricedTurn[]): Record<Speaker, Corner[]> {
  const paths: Record<Speaker, Corner[]> = { you: [], them: [] };
  priced(turns).forEach(({ speaker, action, price }, i) => {
    const mine = paths[speaker];
    const last = mine.at(-1);
    if (last) mine.push({ i, price: last.price });
    mine.push({ i, price });
    const theirs = paths[otherSide(speaker)].at(-1);
    if (action === 'accept' && theirs) paths[otherSide(speaker)].push({ i, price: theirs.price });
  });
  return paths;
}

function niceTicks(min: number, max: number): number[] {
  const raw = (max - min || 100) / 3;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find((m) => m * power >= raw)! * power;
  const first = Math.floor(min / step);
  const count = Math.ceil(max / step) - first + 1;
  return Array.from({ length: count }, (_, k) => (first + k) * step);
}

/** `slots` fixes the columns and `include` widens the price axis, so two charts can share a scale. */
export function chartGeometry(
  turns: PricedTurn[],
  limit: number,
  { slots, include = [] }: { slots?: number; include?: number[] } = {},
) {
  const list = priced(turns);
  const prices = [limit, ...include, ...list.map((t) => t.price)];
  const ticks = niceTicks(Math.min(...prices), Math.max(...prices));
  const [low, high] = [ticks[0]!, ticks.at(-1)!];
  const columns = Math.max(slots ?? list.length, 2) - 1;
  const x = (i: number) => CHART.left + (i * (CHART.width - CHART.left - CHART.right)) / columns;
  const y = (price: number) =>
    CHART.top + ((high - price) / (high - low)) * (CHART.height - CHART.top - CHART.bottom);

  const corners = stepCorners(turns);
  const segments = (['you', 'them'] as const)
    .flatMap((speaker) => {
      const path = corners[speaker];
      return path.slice(1).reduce<{ speaker: Speaker; turn: number; d: string }[]>((out, corner, k) => {
        const from = path[k]!;
        const move = corner.i === from.i ? `V${y(corner.price)}` : `H${x(corner.i)}`;
        const current = out.at(-1);
        if (current?.turn === corner.i) current.d += move;
        else out.push({ speaker, turn: corner.i, d: `M${x(from.i)} ${y(from.price)}${move}` });
        return out;
      }, []);
    })
    .sort((a, b) => a.turn - b.turn);

  return {
    segments,
    dots: list.map((t, i) => ({
      speaker: t.speaker,
      turn: i,
      x: x(i),
      y: y(t.price),
      price: t.price,
      deal: t.action === 'accept' && i === list.length - 1, // an earlier yes was countered
    })),
    ticks: ticks.map((value) => ({ value, y: y(value) })),
    limitY: y(limit),
  };
}
