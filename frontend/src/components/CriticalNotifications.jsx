import '../styles/critical.css';

const formatResult = (n) =>
  n.result_numeric != null
    ? `${Number(n.result_numeric).toLocaleString('en-US', { maximumFractionDigits: 4 })}${n.units ? ` ${n.units}` : ''}`
    : n.result_text || '—';

const formatTime = (value) => (value ? new Date(value).toLocaleString() : '');

/** Critical results section of the Alerts popup: each can be dismissed or opened. */
export function CriticalAlertsSection({ notifications, busyId, error, onDismiss, onView }) {
  if (notifications.length === 0) return null;

  return (
    <section className="critical-alerts-section" aria-labelledby="critical-alerts-heading">
      <div className="critical-alerts-heading-row">
        <svg className="critical-alerts-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
          <line x1="12" y1="9" x2="12" y2="13" />
          <line x1="12" y1="17" x2="12.01" y2="17" />
        </svg>
        <strong id="critical-alerts-heading" className="critical-alerts-heading">
          Critical Results ({notifications.length})
        </strong>
        <span className="critical-alerts-tag">Life-threatening values</span>
      </div>

      {error && (
        <div className="modal-error-banner" role="alert">
          <span>{error}</span>
        </div>
      )}

      <ul className="critical-notify-list">
        {notifications.map((n) => (
          <li key={n.id} className="critical-notify-item">
            <div className="critical-notify-item-main">
              <div className="critical-notify-item-title">
                <strong>{n.test_name}</strong>
                <span className="critical-notify-result">{formatResult(n)}</span>
              </div>
              <p className="critical-notify-meta">
                {n.patient_name || `Patient #${n.patient_id}`} • Test #{n.test_id}
                {n.created_at ? ` • Flagged ${formatTime(n.created_at)}` : ''}
              </p>
              {n.message && <p className="critical-notify-message">{n.message}</p>}
            </div>
            <div className="critical-notify-actions">
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => onDismiss(n)}
                disabled={busyId === n.id}
                id={`dismiss-notification-${n.id}-btn`}
              >
                {busyId === n.id ? 'Dismissing…' : 'Dismiss'}
              </button>
              <button
                type="button"
                className="btn btn-critical btn-sm"
                onClick={() => onView(n)}
                id={`view-notification-${n.id}-btn`}
              >
                View Test Details
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
