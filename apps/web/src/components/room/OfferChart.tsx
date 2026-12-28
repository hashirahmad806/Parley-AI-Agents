import { useGSAP } from '@gsap/react';
import { useRef } from 'react';
import { CHART, chartGeometry, type PricedTurn } from '../../lib/chart';
import { money } from '../../lib/money';
import { calm, gsap } from '../../lib/motion';

interface Props {
  turns: PricedTurn[];
  limit: number;
  currency: string;
  otherSide: string;
  scale: { slots?: number; include: number[] };
}

export function OfferChart({ turns, limit, currency, otherSide, scale }: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const chart = chartGeometry(turns, limit, scale);
  const newest = chart.dots.length - 1;
  const name = (speaker: string) => (speaker === 'you' ? 'Your agent' : otherSide);

  useGSAP(
    () => {
      if (calm() || newest < 0) return;
      const now = `[data-turn="${newest}"]`;
      gsap.fromTo(
        `path${now}`,
        { strokeDasharray: 1, strokeDashoffset: 1 },
        { strokeDashoffset: 0, duration: 0.6 },
      );
      gsap.from(`circle${now}`, { scale: 0, transformOrigin: '50% 50%', duration: 0.4, ease: 'back.out(3)' });
    },
    { dependencies: [newest], scope: svg },
  );

  return (
    <figure className="card">
      <svg
        ref={svg}
        className="chart"
        viewBox={`0 0 ${CHART.width} ${CHART.height}`}
        role="img"
        aria-label="Offers so far"
      >
        {chart.ticks.map(({ value, y }) => (
          <g key={value}>
            <path className="c-grid" d={`M${CHART.left} ${y}H${CHART.width - CHART.right}`} />
            <text className="c-text" x={CHART.left - 8} y={y + 4} textAnchor="end">
              {money(value, currency)}
            </text>
          </g>
        ))}
        <path className="c-limit" d={`M${CHART.left} ${chart.limitY}H${CHART.width - CHART.right}`} />
        <text className="c-text" x={CHART.left + 6} y={chart.limitY + 13}>
          your limit
        </text>
        {chart.segments.map((s) => (
          <path
            key={`${s.speaker}${s.turn}`}
            className={`c-line c-${s.speaker}`}
            d={s.d}
            pathLength={1}
            data-turn={s.turn}
          />
        ))}
        {chart.dots.map((d) => (
          <circle
            key={d.turn}
            className={`c-dot c-${d.deal ? 'deal' : d.speaker}-fill`}
            cx={d.x}
            cy={d.y}
            r={d.deal ? 7 : 4.5}
            data-turn={d.turn}
          >
            <title>{`${d.deal ? 'Deal' : name(d.speaker)}: ${money(d.price, currency)}`}</title>
          </circle>
        ))}
      </svg>
      <figcaption className="mt-2 flex flex-wrap gap-3.5 text-xs text-muted">
        <span>
          <i className="mr-1.5 inline-block size-2.5 rounded-full bg-you" />
          Your agent
        </span>
        <span>
          <i className="mr-1.5 inline-block size-2.5 rounded-full bg-them" />
          {otherSide}
        </span>
        <span>
          <i className="mr-1.5 inline-block size-2.5 rounded-full bg-deal" />
          Deal
        </span>
      </figcaption>
      <details className="mt-2.5 text-[13px]">
        <summary className="cursor-pointer text-muted">Show as table</summary>
        <table className="mt-2 w-full text-left tabular-nums">
          <thead>
            <tr>
              <th>Turn</th>
              <th>Who</th>
              <th>Price</th>
            </tr>
          </thead>
          <tbody>
            {chart.dots.map((d) => (
              <tr key={d.turn} className="border-b border-line">
                <td>{d.turn + 1}</td>
                <td>{name(d.speaker)}</td>
                <td>
                  {money(d.price, currency)}
                  {d.deal ? ' (deal)' : ''}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
