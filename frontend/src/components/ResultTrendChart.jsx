import { useMemo, useState } from 'react';
import { FLAG_LABELS, formatDate } from '../services/portal';

// One test's released numeric results over time, with the normal range shaded.
// Single series, so no legend: the heading above the chart names it.
const W = 640;
const H = 260;
const M = { top: 20, right: 72, bottom: 34, left: 52 };
const PLOT_W = W - M.left - M.right;
const PLOT_H = H - M.top - M.bottom;

const SERIES = '#257de0';
const OUT_OF_RANGE = '#dc3c3d';
const SURFACE = '#ffffff';
const GRID = '#e2e8f0';
const BAND = '#eef2f6';
const TEXT = '#0f172a';
const TEXT_DIM = '#64748b';

function niceTicks(min, max, count = 4) {
  const span = max - min || Math.abs(max) || 1;
  const raw = span / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || raw;
  const start = Math.floor(min / step) * step;
  const end = Math.ceil(max / step) * step;
  const ticks = [];
  for (let v = start; v <= end + step / 2; v += step) ticks.push(Number(v.toFixed(6)));
  return ticks;
}

export default function ResultTrendChart({ results }) {
  const [active, setActive] = useState(null);

  const chart = useMemo(() => {
    const points = results
      .filter((r) => r.released && r.result_numeric != null)
      .map((r) => ({ ...r, t: new Date(r.collection_datetime).getTime(), v: r.result_numeric }))
      .sort((a, b) => a.t - b.t);
    if (points.length === 0) return null;

    // Use the most recent reference range for the band.
    const latest = points[points.length - 1];
    const low = latest.reference_range_low;
    const high = latest.reference_range_high;

    const values = points.map((p) => p.v).concat([low, high].filter((v) => v != null));
    const ticks = niceTicks(Math.min(...values), Math.max(...values));
    const yMin = ticks[0];
    const yMax = ticks[ticks.length - 1];

    const tMin = points[0].t;
    const tMax = latest.t;
    const x = (t) => M.left + (tMax === tMin ? PLOT_W / 2 : ((t - tMin) / (tMax - tMin)) * PLOT_W);
    const y = (v) => M.top + PLOT_H - ((v - yMin) / (yMax - yMin || 1)) * PLOT_H;

    const placed = points.map((p) => ({ ...p, x: x(p.t), y: y(p.v) }));
    const path = placed.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');

    let band = null;
    if (low != null || high != null) {
      const top = y(high != null ? high : yMax);
      const bottom = y(low != null ? low : yMin);
      band = { top, height: Math.max(0, bottom - top) };
    }

    // First, middle, and last dates; every date when there are only two.
    const xTicks = placed.length > 2
      ? [placed[0], placed[Math.floor(placed.length / 2)], placed[placed.length - 1]]
      : placed;

    return { placed, path, ticks, y, band, xTicks, units: latest.units || '' };
  }, [results]);

  if (!chart) return null;

  const { placed, path, ticks, y, band, xTicks, units } = chart;
  const last = placed[placed.length - 1];
  const hovered = active != null ? placed[active] : null;
  const name = placed[0].test_name;

  return (
    <div className="trend-chart">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`${name} results over time, ${placed.length} values. The table above lists every value.`}
        onMouseLeave={() => setActive(null)}
      >
        {band && (
          <g>
            <rect x={M.left} y={band.top} width={PLOT_W} height={band.height} fill={BAND} />
            <text x={M.left + 6} y={band.top + 13} fontSize="11" fill={TEXT_DIM}>
              Normal range
            </text>
          </g>
        )}

        {ticks.map((t) => (
          <g key={t}>
            <line x1={M.left} x2={M.left + PLOT_W} y1={y(t)} y2={y(t)} stroke={GRID} strokeWidth="1" />
            <text x={M.left - 8} y={y(t) + 4} fontSize="11" fill={TEXT_DIM} textAnchor="end">
              {t}
            </text>
          </g>
        ))}
        {units && (
          <text x={M.left - 8} y={M.top - 8} fontSize="11" fill={TEXT_DIM} textAnchor="end">
            {units}
          </text>
        )}

        {xTicks.map((p) => (
          <text key={p.id} x={p.x} y={H - 10} fontSize="11" fill={TEXT_DIM} textAnchor="middle">
            {formatDate(p.collection_datetime)}
          </text>
        ))}

        {hovered && (
          <line x1={hovered.x} x2={hovered.x} y1={M.top} y2={M.top + PLOT_H} stroke={TEXT_DIM} strokeWidth="1" />
        )}

        <path d={path} fill="none" stroke={SERIES} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />

        {placed.map((p, i) => {
          const out = p.flag === 'high' || p.flag === 'low';
          return (
            <g key={p.id}>
              <circle cx={p.x} cy={p.y} r={hovered === p ? 6 : 4.5} fill={out ? OUT_OF_RANGE : SERIES} stroke={SURFACE} strokeWidth="2" />
              {out && (
                <text x={p.x} y={p.y - 10} fontSize="10" fontWeight="700" fill={TEXT} textAnchor="middle">
                  {p.flag === 'high' ? '▲ H' : '▼ L'}
                </text>
              )}
              {/* Larger invisible hit target, also reachable by keyboard */}
              <circle
                cx={p.x}
                cy={p.y}
                r="14"
                fill="transparent"
                tabIndex={0}
                aria-label={`${formatDate(p.collection_datetime)}: ${p.v} ${units}${out ? `, ${FLAG_LABELS[p.flag]}` : ''}`}
                onMouseEnter={() => setActive(i)}
                onFocus={() => setActive(i)}
                onBlur={() => setActive(null)}
                style={{ cursor: 'pointer', outline: 'none' }}
              />
            </g>
          );
        })}

        {/* Direct label on the latest value */}
        <text x={last.x + 10} y={last.y + 4} fontSize="12" fontWeight="600" fill={TEXT}>
          {last.v} {units}
        </text>
      </svg>

      {hovered && (
        <div
          className="trend-tooltip"
          style={{
            left: `${(hovered.x / W) * 100}%`,
            top: `${(hovered.y / H) * 100}%`,
          }}
          role="status"
        >
          <div className="trend-tooltip-date">{formatDate(hovered.collection_datetime)}</div>
          <div className="trend-tooltip-value">
            {hovered.v} {units}
            {hovered.flag && hovered.flag !== 'normal' && (
              <span className={`flag-badge flag-${hovered.flag}`}>{FLAG_LABELS[hovered.flag]}</span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
