import { describe, expect, it } from 'vitest';
import { chartGeometry, stepCorners } from './chart';

const turns = [
  { speaker: 'them', action: 'listing', price: 60000 },
  { speaker: 'you', action: 'offer', price: 46000 },
  { speaker: 'them', action: 'offer', price: 50000 },
  { speaker: 'you', action: 'accept', price: 50000 },
] as const;

describe('price chart', () => {
  it('steps each side and ends both at the deal', () => {
    const { you, them } = stepCorners([...turns]);
    expect(you).toEqual([
      { i: 1, price: 46000 },
      { i: 3, price: 46000 },
      { i: 3, price: 50000 },
    ]);
    expect(them.at(-1)).toEqual({ i: 3, price: 50000 });
  });

  it('keeps every point inside the drawing and marks the deal', () => {
    const chart = chartGeometry([...turns], 52000);
    for (const dot of chart.dots) {
      expect(dot.x).toBeGreaterThanOrEqual(0);
      expect(dot.x).toBeLessThanOrEqual(360);
      expect(dot.y).toBeGreaterThanOrEqual(0);
      expect(dot.y).toBeLessThanOrEqual(200);
    }
    expect(chart.dots.at(-1)).toMatchObject({ deal: true, price: 50000 });
    expect(chart.ticks[0].value).toBeLessThanOrEqual(46000);
    expect(chart.ticks.at(-1)!.value).toBeGreaterThanOrEqual(60000);
    expect(chart.segments.map((s) => s.turn)).toEqual([2, 3, 3]);
  });

  it('marks only the final yes as the deal, not one you countered', () => {
    const countered = [
      ...turns,
      { speaker: 'you', action: 'offer', price: 49000 },
      { speaker: 'them', action: 'accept', price: 49000 },
    ] as const;
    const deals = chartGeometry([...countered], 52000).dots.filter((d) => d.deal);
    expect(deals.map((d) => d.price)).toEqual([49000]);
  });
});
