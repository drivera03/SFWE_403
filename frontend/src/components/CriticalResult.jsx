import { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import '../styles/critical.css';

function AlertIcon({ className }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.25"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
      <line x1="12" y1="9" x2="12" y2="13" />
      <line x1="12" y1="17" x2="12.01" y2="17" />
    </svg>
  );
}

/** Red "Critical" badge shown next to flagged tests. */
export function CriticalBadge({ size = 'md' }) {
  return (
    <span className={`critical-badge critical-badge-${size}`} title="Critical result: life-threatening value">
      <AlertIcon className="critical-badge-icon" />
      Critical
    </span>
  );
}

/** "Show Critical Results" button; renders nothing for tests that are not flagged. */
export function ShowCriticalButton({ test, onClick, size = 'sm' }) {
  if (!test?.is_critical) return null;
  return (
    <button
      type="button"
      className={`btn btn-critical btn-icon-gap ${size === 'sm' ? 'btn-sm' : ''}`}
      onClick={() => onClick(test)}
      id={`show-critical-${test.id}-btn`}
    >
      <AlertIcon className="btn-critical-icon" />
      Show Critical Results
    </button>
  );
}

const fmt = (value) => (value == null ? '—' : Number(value).toLocaleString('en-US', { maximumFractionDigits: 4 }));

const fmtDate = (value) => (value ? new Date(value).toLocaleString() : '—');

/**
 * Horizontal gauge placing the result against the normal reference range and
 * the critical limits: red beyond the critical limits, amber outside the normal
 * range, green inside it.
 */
function RangeGauge({ test }) {
  const value = Number(test.result_numeric);
  const refLow = test.reference_range_low;
  const refHigh = test.reference_range_high;
  const critLow = test.critical_low;
  const critHigh = test.critical_high;

  const points = [value, refLow, refHigh, critLow, critHigh].filter((p) => p != null).map(Number);
  let min = Math.min(...points);
  let max = Math.max(...points);
  const pad = (max - min || Math.abs(max) || 1) * 0.12;
  min -= pad;
  max += pad;
  const pct = (v) => `${Math.min(100, Math.max(0, ((Number(v) - min) / (max - min)) * 100))}%`;
  const width = (a, b) => `calc(${pct(b)} - ${pct(a)})`;

  const ticks = [
    critLow != null && { value: critLow, label: 'Critical low', tone: 'critical' },
    refLow != null && { value: refLow, label: 'Normal low', tone: 'normal' },
    refHigh != null && { value: refHigh, label: 'Normal high', tone: 'normal' },
    critHigh != null && { value: critHigh, label: 'Critical high', tone: 'critical' },
  ].filter(Boolean);

  const summary = [
    `Result ${fmt(value)}`,
    refLow != null && refHigh != null && `normal range ${fmt(refLow)} to ${fmt(refHigh)}`,
    critLow != null && `critical low ${fmt(critLow)}`,
    critHigh != null && `critical high ${fmt(critHigh)}`,
  ].filter(Boolean).join(', ');

  return (
    <div className="critical-gauge" role="img" aria-label={summary}>
      <div className="critical-gauge-bar">
        <div className="critical-gauge-track">
          {refLow != null && refHigh != null && (
            <div className="critical-gauge-zone zone-normal" style={{ left: pct(refLow), width: width(refLow, refHigh) }} />
          )}
          {critLow != null && <div className="critical-gauge-zone zone-critical" style={{ left: 0, width: pct(critLow) }} />}
          {critHigh != null && (
            <div className="critical-gauge-zone zone-critical" style={{ left: pct(critHigh), right: 0 }} />
          )}
        </div>
        <div className="critical-gauge-marker" style={{ left: pct(value) }}>
          <span className="critical-gauge-marker-label">
            {fmt(value)}
            {test.units ? ` ${test.units}` : ''}
          </span>
        </div>
      </div>
      <div className="critical-gauge-ticks">
        {ticks.map((tick) => (
          <div key={tick.label} className={`critical-gauge-tick tick-${tick.tone}`} style={{ left: pct(tick.value) }}>
            <span className="critical-gauge-tick-value">{fmt(tick.value)}</span>
            <span className="critical-gauge-tick-label">{tick.label}</span>
          </div>
        ))}
      </div>
      <div className="critical-gauge-legend" aria-hidden="true">
        <span><i className="legend-swatch zone-critical" /> Critical</span>
        <span><i className="legend-swatch zone-abnormal" /> Abnormal</span>
        <span><i className="legend-swatch zone-normal" /> Normal</span>
      </div>
    </div>
  );
}

/** Detailed view of a critical result, opened from "Show Critical Results". */
export function CriticalResultModal({ test, patientName, detailsHref, onClose }) {
  const closeRef = useRef(null);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  if (!test) return null;

  const hasNumeric = test.result_numeric != null;
  const rangeText =
    test.reference_range_low != null && test.reference_range_high != null
      ? `${fmt(test.reference_range_low)} – ${fmt(test.reference_range_high)}${test.units ? ` ${test.units}` : ''}`
      : test.reference_range_text || '—';
  const resultText = hasNumeric
    ? `${fmt(test.result_numeric)}${test.units ? ` ${test.units}` : ''}`
    : test.result_text || '—';

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="critical-modal-title"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-card critical-modal">
        <div className="critical-modal-header">
          <span className="critical-modal-icon">
            <AlertIcon className="modal-icon" />
          </span>
          <div>
            <p className="critical-modal-eyebrow">Critical result</p>
            <h3 id="critical-modal-title" className="critical-modal-title">{test.test_name}</h3>
            <p className="critical-modal-sub">
              Test #{test.id}
              {patientName ? ` • ${patientName}` : ''}
            </p>
          </div>
        </div>

        <div className="critical-result-panel">
          <div className="critical-result-value">
            <span className="critical-result-label">Result</span>
            <span className="critical-result-number">{resultText}</span>
          </div>
          <div className="critical-result-value">
            <span className="critical-result-label">{hasNumeric ? 'Normal range' : 'Expected'}</span>
            <span className="critical-result-reference">{rangeText}</span>
          </div>
        </div>

        {test.critical_reason && (
          <p className="critical-reason">
            <AlertIcon className="critical-reason-icon" />
            <span>{test.critical_reason}</span>
          </p>
        )}

        {hasNumeric && <RangeGauge test={test} />}

        <dl className="critical-facts">
          <div>
            <dt>Status</dt>
            <dd className="critical-fact-capitalize">{test.status}</dd>
          </div>
          <div>
            <dt>Results received</dt>
            <dd>{fmtDate(test.results_received_datetime)}</dd>
          </div>
          <div>
            <dt>Sample</dt>
            <dd>
              <span className="critical-fact-capitalize">{test.sample_type}</span> • {test.sample_id}
            </dd>
          </div>
          <div>
            <dt>Collected</dt>
            <dd>{fmtDate(test.collection_datetime)}</dd>
          </div>
          <div>
            <dt>Ordering physician</dt>
            <dd>{test.physician?.name || `Physician #${test.physician_id}`}</dd>
          </div>
          <div>
            <dt>Report ID</dt>
            <dd>{test.report_id}</dd>
          </div>
        </dl>

        <div className="modal-actions critical-modal-actions">
          {detailsHref && (
            <Link to={detailsHref} className="btn btn-secondary">
              Open Test Details
            </Link>
          )}
          <button ref={closeRef} type="button" className="btn btn-primary" onClick={onClose} id="close-critical-modal-btn">
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
